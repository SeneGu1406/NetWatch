import logging

from urllib.parse import urlsplit

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.common.exceptions import TimeoutException, WebDriverException

from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

from app.wan_parser import (
    WanObservation,
    WanParseError,
    parse_online_detection
)


logger = logging.getLogger(__name__)


class WanMonitorError(RuntimeError):
    pass

class WanSessionUncertainError(WanMonitorError):
    """Não foi possível garantir o encerramento da sessão administrativa."""


def create_chrome_driver(headless: bool = True):
    options = webdriver.ChromeOptions()

    if headless:
        options.add_argument("--headless")

    return webdriver.Chrome(options=options)


class WanMonitor:

    def __init__(
        self,
        base_url: str,
        username: str,
        password: str,
        timeout: float = 10,
        driver_factory=None
    ):

        self.base_url = base_url.rstrip("/")
        self.username = username
        self.password = password
        self.timeout = timeout

        self.driver_factory = (
            driver_factory or webdriver.Chrome
        )

    def _same_origin(self, url: str) -> bool:
        page = urlsplit(url)
        expected = urlsplit(self.base_url)
        return (page.scheme, page.hostname, page.port) == (
            expected.scheme, expected.hostname, expected.port
        )

    def _login(self, driver, wait) -> dict[str, WanObservation] | None:

        driver.get(self.base_url + "/")

        username_field = wait.until(
            EC.visibility_of_element_located(
                (By.ID, "txt_usr_name")
            )
        )

        password_field = wait.until(
            EC.visibility_of_element_located(
                (By.ID, "txt_password")
            )
        )

        # Não envie credenciais se a página tiver redirecionado para outro host.
        if not self._same_origin(driver.current_url):
            raise WanSessionUncertainError(
                "Página de login não corresponde ao roteador configurado."
            )

        username_field.send_keys(self.username)
        password_field.send_keys(self.password)

        login_button = wait.until(
            EC.element_to_be_clickable(
                (By.ID, "btn_logon")
            )
        )

        login_button.click()

        try:
            wait.until(
                EC.frame_to_be_available_and_switch_to_it(
                    (By.NAME, "mainFrame")
                )
            )
        except TimeoutException:
            # Alguns carregamentos do firmware terminam sem os frames.
            # Não repita o POST de login: consulte apenas a página de
            # diagnóstico, dentro da mesma sessão, se a origem e o
            # estado atual forem compatíveis com a navegação esperada.
            driver.switch_to.default_content()
            return self._read_without_main_frame(driver, wait)

        return None

    def _read_without_main_frame(
        self, driver, wait
    ) -> dict[str, WanObservation]:
        current_url = driver.current_url
        if not self._same_origin(current_url):
            logger.warning("WAN: mainFrame ausente; origem inesperada.")
            raise WanSessionUncertainError(
                "Não foi possível confirmar o login no roteador."
            )

        path = urlsplit(current_url).path
        if path not in ("/", "/logon/loginJump.htm", "/userRpm/Index.htm"):
            logger.warning("WAN: mainFrame ausente; página inesperada.")
            raise WanSessionUncertainError(
                "Não foi possível confirmar o login no roteador."
            )

        state = driver.execute_script("""
            return {
                ready: document.readyState === "complete",
                frames: window.frames.length,
                loginField: !!document.getElementById("txt_usr_name"),
                logonInfo: typeof logonInfo !== "undefined",
                emptyBody: !document.body || !document.body.innerText.trim()
            };
        """)

        if (
            not isinstance(state, dict)
            or state.get("ready") is not True
            or state.get("frames") != 0
            or state.get("loginField") is not False
            or state.get("logonInfo") is not False
            or state.get("emptyBody") is not True
        ):
            logger.warning(
                "WAN: mainFrame ausente em %s; página não é vazia.",
                path
            )
            raise WanSessionUncertainError(
                "Não foi possível confirmar o login no roteador."
            )

        logger.warning(
            "WAN: mainFrame ausente em %s; consulta direta na mesma sessão.",
            path
        )
        diagnostic_path = "/userRpm/DiagnosticOnline.htm"

        try:
            driver.get(self.base_url + diagnostic_path + "?refresh")

            def get_authenticated_html(d):
                if (
                    not self._same_origin(d.current_url)
                    or urlsplit(d.current_url).path != diagnostic_path
                ):
                    return False

                html = d.page_source
                if "diaOnlineListPara" in html and "diaOnlinePara" in html:
                    return html
                return False

            html = wait.until(get_authenticated_html)
            observations = parse_online_detection(html)

        except (WebDriverException, WanParseError) as exc:
            logger.warning(
                "WAN: consulta direta inconclusiva (%s); nenhum novo login.",
                type(exc).__name__
            )
            raise WanSessionUncertainError(
                "Não foi possível confirmar o acesso ao diagnóstico."
            ) from exc

        logger.info("WAN: diagnóstico direto validado na mesma sessão.")
        return observations

    def _read_observations(
        self,
        driver,
        wait
    ) -> dict[str, WanObservation]:

        driver.execute_script(
            "window.location.href = "
            "'/userRpm/Diagnostic.htm';"
        )

        wait.until(
            lambda d: d.execute_script(
                "return window.location.pathname"
            ) == "/userRpm/Diagnostic.htm"
        )

        driver.execute_script(
            "window.location.href = "
            "'/userRpm/DiagnosticOnline.htm';"
        )

        def get_diagnostic_html(d):

            html = d.page_source

            if (
                "diaOnlineListPara" in html
                and "diaOnlinePara" in html
            ):
                return html

            return False

        html = wait.until(get_diagnostic_html)

        return parse_online_detection(html)

    def _logout(self, driver, wait):

        driver.switch_to.default_content()

        # O logout manual parte de Index.htm. Navegar pelo documento
        # autenticado reproduz a origem da navegação e permite ao
        # navegador enviar o Referer normalmente, ao contrário de
        # abrir o endereço do logout como uma nova navegação externa.
        current_url = driver.current_url
        if (
            not self._same_origin(current_url)
            or urlsplit(current_url).path not in (
                "/userRpm/Index.htm",
                "/userRpm/Diagnostic.htm",
                "/userRpm/DiagnosticOnline.htm"
            )
        ):
            logger.error("WAN: página inesperada antes do logout.")
            raise WanSessionUncertainError(
                "Não foi possível iniciar o logout a partir da sessão."
            )

        driver.execute_script(
            "window.location.href = arguments[0];",
            self.base_url + "/logon/logout.htm"
        )

        def login_page_after_logout(d):
            url = d.current_url
            if (
                not self._same_origin(url)
                or urlsplit(url).path != "/logon/logon.htm"
            ):
                return False

            users = d.find_elements(By.ID, "txt_usr_name")
            passwords = d.find_elements(By.ID, "txt_password")
            return bool(
                users and passwords
                and users[0].is_displayed()
                and passwords[0].is_displayed()
            )

        wait.until(login_page_after_logout)

        # A tela de login é a confirmação observável deste passo.
        # O próximo ciclo ainda pode indicar uma sessão pendente.
        logger.info("WAN: retorno à página de login após logout.")

    def check(self) -> dict[str, WanObservation]:

        driver = None
        wait = None

        authenticated = False
        login_started = False
        cleanup_ok = True
        error = None

        try:

            driver = self.driver_factory()

            driver.set_page_load_timeout(
                self.timeout
            )

            wait = WebDriverWait(
                driver,
                self.timeout
            )

            login_started = True
            login_observations = self._login(driver, wait)

            authenticated = True

            if isinstance(login_observations, dict):
                # A recuperação já leu e validou as duas WANs.
                observations = login_observations
            else:
                observations = self._read_observations(
                    driver,
                    wait
                )

        except (WebDriverException, WanParseError) as exc:

            error = exc

        finally:

            if driver is not None:

                try:

                    if authenticated:
                        self._logout(driver, wait)

                except WebDriverException:

                    cleanup_ok = False

                    logger.error(
                        "Falha ao encerrar a sessão do roteador."
                    )

                finally:

                    try:
                        driver.quit()

                    except WebDriverException:

                        cleanup_ok = False

                        logger.error(
                            "Falha ao encerrar o navegador."
                        )

        # Mesmo quando a leitura também falha, a incerteza sobre a sessão
        # tem prioridade: não podemos abrir outra sessão automaticamente.
        if not cleanup_ok or (login_started and not authenticated):
            raise WanSessionUncertainError(
                "Encerramento da sessão não confirmado."
            ) from error

        if error is not None:
            raise WanMonitorError(
                "Falha ao consultar as WANs."
            ) from error

        return observations

    