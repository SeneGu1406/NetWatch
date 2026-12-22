# NetWatch

Monitoramento de conectividade e incidentes de rede, desenvolvido em Python para ambientes com dois links de internet.

O NetWatch acompanha a disponibilidade da rede, recebe mensagens Syslog do roteador, monitora individualmente as interfaces WAN1 e WAN2 e envia notificações por e-mail sobre falhas e recuperações. Os dados são armazenados em SQLite para consulta posterior.

O projeto surgiu de uma necessidade real de infraestrutura: identificar a indisponibilidade de uma operadora mesmo quando a internet continua acessível pelo link de contingência (failover).

**Situação:** versão 1.0.0 homologada em ambiente real e implantada em Windows Server 2016, com execução contínua em segundo plano pelo Agendador de Tarefas do Windows. Foram validados o monitoramento de conectividade, o diagnóstico individual das WANs, a recepção de Syslog, a persistência dos dados e o envio de notificações por e-mail.

## Funcionalidades

- Recebimento de mensagens Syslog via UDP, com filtro pelo IP do roteador.
- Monitoramento de conectividade geral por testes de ping, DNS e HTTPS.
- Consulta individual das interfaces WAN1 e WAN2 por meio do painel do roteador.
- Classificação de falhas de conectividade e diagnóstico das WANs.
- Histórico persistente de eventos, verificações e incidentes.
- Confirmação de falhas e recuperações após duas verificações consecutivas.
- Prevenção de incidentes e notificações duplicadas para a mesma transição.
- Notificações de abertura e recuperação por e-mail.
- Fila persistente de notificações com retentativas após falhas de envio.
- Processamento concorrente dos monitores, receptor Syslog e notificações.
- Logs com rotação de arquivos e encerramento coordenado das threads.

O NetWatch apenas monitora. Ele não configura o roteador, não altera as regras de failover e não reinicia os equipamentos.

## Tecnologias

- Python 3.13, com desenvolvimento realizado na versão 3.13.7 e implantação no servidor utilizando a versão 3.13.17.
- SQLite para armazenamento local.
- Selenium 4.55.0, Chrome for Testing e ChromeDriver para consulta ao painel do roteador.
- SMTP com SSL/TLS para envio de e-mails.
- Bibliotecas padrão do Python, incluindo socket, threading, sqlite3, logging e unittest.

A consulta das WANs foi homologada no TP-Link TL-R480T+ v7.0. Outros modelos e versões de firmware não foram validados.

## Arquitetura

```text
NetWatch (main.py)
|
+-- SyslogReceiver
|   +-- SyslogParser
|
+-- ContinuousMonitor
|   +-- ConnectivityMonitor
|   +-- classifier.py
|
+-- WanContinuousMonitor (opcional)
|   +-- WanMonitor
|   +-- wan_parser.py
|
+-- Database (SQLite)
|   +-- Eventos, verificações e incidentes
|   +-- Estado das confirmações
|   +-- Fila de notificações
|
+-- NotificationWorker
    +-- EmailNotifier (SMTP)
```

O monitor de conectividade geral, o monitor das WANs (quando habilitado) e o worker de notificações executam em threads próprias. O receptor Syslog permanece na thread principal. Os componentes compartilham o banco de dados, mas abrem conexões SQLite para suas operações. O encerramento é coordenado por um evento de parada compartilhado.

### Fluxo de monitoramento

1. O monitor geral verifica o gateway, um IP externo (1.1.1.1), a resolução DNS e o acesso HTTPS (www.google.com).
2. O monitor das WANs autentica-se no painel do roteador, consulta o diagnóstico das duas interfaces e encerra a sessão.
3. Cada verificação é armazenada no SQLite.
4. A lógica de incidentes confirma uma falha após duas observações consecutivas de falha e confirma a recuperação após duas observações saudáveis.
5. Uma transição de abertura ou recuperação é registrada junto à respectiva notificação pendente.
6. O worker tenta enviar a notificação por e-mail e atualiza o estado do envio. Em caso de falha de transporte, a notificação permanece pendente para retentativa.

A conectividade geral e cada WAN possuem estados de incidente independentes (GENERAL, WAN1 e WAN2). Uma consulta inconclusiva não é considerada uma queda ou recuperação confirmada.

Os horários persistidos no banco e apresentados nos e-mails de incidente utilizam UTC. A duração é calculada entre a abertura e a recuperação confirmadas, e não necessariamente entre o instante físico da falha e seu término.

## Estrutura do projeto

```text
NetWatch/
|-- app/
|   |-- __init__.py
|   |-- classifier.py
|   |-- connectivity.py
|   |-- continuous_monitor.py
|   |-- database.py
|   |-- email_notifier.py
|   |-- incidents.py
|   |-- notification_worker.py
|   |-- parser.py
|   |-- receiver.py
|   |-- wan_continuous_monitor.py
|   |-- wan_monitor.py
|   +-- wan_parser.py
|-- tests/
|   +-- Simulador de Syslog e testes automatizados
|-- .gitignore
|-- main.py
|-- requirements.txt
+-- README.md
```

As pastas `data/` e `logs/` são criadas durante a execução, conforme necessário. Ambientes virtuais, bancos de dados locais, logs e arquivos de configuração confidenciais não devem ser versionados.

## Instalação

Os comandos abaixo consideram o PowerShell no Windows, dentro da pasta do projeto.

### 1. Preparar o ambiente

Tenha o Python 3.13 instalado. Para utilizar o monitor das WANs, também é necessário ter um Chrome compatível instalado e o Selenium conseguir inicializar o ChromeDriver.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Consulte as opções disponíveis:

```powershell
python main.py --help
```

### 2. Configurar o e-mail

A configuração SMTP é obrigatória para iniciar a aplicação. O NetWatch utiliza SMTP com SSL/TLS na porta 465.

Substitua os exemplos pelos dados da sua própria conta de e-mail:

```powershell
$env:NETWATCH_SMTP_HOST = "mail.example.com"
$env:NETWATCH_SMTP_USERNAME = "netwatch@example.com"
$env:NETWATCH_SMTP_RECIPIENT = "ti@example.com"
$env:NETWATCH_SMTP_PASSWORD = [System.Net.NetworkCredential]::new("", (Read-Host "Senha SMTP" -AsSecureString)).Password
```

A senha é digitada sem exibição no terminal, mas fica disponível em texto no ambiente do processo. Não compartilhe a saída das variáveis de ambiente, não grave senhas no código e não as inclua em commits.

#### Múltiplos destinatários

O NetWatch permite configurar vários destinatários de e-mail na mesma variável de ambiente, separando os endereços por vírgulas:

```powershell
$env:NETWATCH_SMTP_RECIPIENT = "ti@example.com,gestao@example.com,monitoramento@example.com"
```

O envio para múltiplos destinatários foi validado por meio de um teste real do componente EmailNotifier, com recebimento confirmado em três endereços distintos.

Nesta versão, o estado de envio é controlado por notificação, não individualmente por destinatário. Uma recusa parcial pelo servidor SMTP pode não ser identificada como falha de envio.

### 3. Configurar o acesso ao roteador

Esta configuração é necessária somente quando o monitor das WANs estiver habilitado.

```powershell
$env:NETWATCH_ROUTER_USERNAME = "admin"
$env:NETWATCH_ROUTER_PASSWORD = [System.Net.NetworkCredential]::new("", (Read-Host "Senha do roteador" -AsSecureString)).Password
```

As variáveis configuradas nos exemplos valem para a sessão atual do PowerShell e seus processos filhos. Uma nova sessão precisa recebê-las novamente. Para execução automática, configure a entrega protegida das credenciais à conta de serviço utilizada.

O painel do firmware homologado usa HTTP na rede local. Utilize o monitor somente em rede administrativa confiável, com autorização de acesso ao equipamento.

## Execução

### Homologação (conectividade geral e WANs)

Exemplo com um roteador de endereço 192.168.0.1 e um banco independente do histórico principal:

```powershell
$runId = Get-Date -Format "yyyyMMdd-HHmmss"
$testDir = "data\homologacao-wan-$runId"

python main.py `
    --router 192.168.0.1 `
    --enable-wan-monitor `
    --wan-interval 60 `
    --wan1-provider "Operadora 1" `
    --wan2-provider "Operadora 2" `
    --db-path "$testDir\netwatch.db" `
    --log-dir "$testDir\logs"
```

A recepção Syslog permanece restrita à interface local (127.0.0.1) neste exemplo. O monitoramento ativo consulta o roteador normalmente. Os e-mails de alerta serão enviados ao destinatário configurado.

### Monitoramento com recebimento de Syslog pela rede

No computador responsável pelo monitoramento, substitua os endereços abaixo pelos valores reais. Neste exemplo, 192.168.0.10 é o IP LAN do computador que executa o NetWatch, e 192.168.0.1 é o IP do roteador.

```powershell
python main.py `
    --host 192.168.0.10 `
    --port 514 `
    --router 192.168.0.1 `
    --enable-wan-monitor `
    --wan-interval 120 `
    --wan1-provider "Operadora 1" `
    --wan2-provider "Operadora 2"
```

Configure o roteador para enviar Syslog via UDP ao IP do computador de monitoramento e à mesma porta utilizada em `--port`. Ajuste o firewall de entrada para permitir o tráfego necessário somente do roteador na rede local. Não exponha o receptor Syslog à internet.

Se o equipamento enviar Syslog por uma porta diferente, utilize no NetWatch a porta correspondente e ajuste o firewall. O filtro por IP não autentica mensagens UDP.

Para executar somente o monitoramento geral e o receptor Syslog, omita `--enable-wan-monitor` e as opções específicas das WANs. O Chrome e as credenciais do roteador não serão exigidos nesse modo.

Encerre a aplicação pelo terminal com Ctrl+C e aguarde a mensagem de encerramento.

### Implantação contínua no Windows Server

A versão 1.0.0 foi implantada e homologada em um ambiente empresarial utilizando Windows Server 2016 Standard.

A implantação contempla:

- Ambiente virtual Python dedicado à aplicação.
- Conta local de execução sem privilégios administrativos.
- Permissões restritas aos arquivos da aplicação.
- Permissões de gravação específicas para os diretórios de dados e logs.
- Armazenamento protegido das credenciais utilizando a API de proteção de dados do Windows (DPAPI).
- Script PowerShell para carregamento das configurações e inicialização do NetWatch.
- Chrome for Testing e ChromeDriver com versões compatíveis e armazenados localmente.
- Selenium Manager configurado para operação offline, evitando a necessidade de baixar o navegador ou seu driver durante uma indisponibilidade da internet.
- Recepção Syslog pela porta UDP 514, com regra de firewall restrita ao endereço IP do roteador.
- Execução automática pelo Agendador de Tarefas do Windows, sem dependência de uma sessão interativa.
- Configuração de reinicialização da tarefa em caso de falha do processo.

As configurações específicas do ambiente de produção, incluindo credenciais, endereços internos e scripts locais de implantação, não são distribuídas neste repositório.

A inicialização não interativa pelo Agendador de Tarefas foi validada. O acionamento após uma reinicialização real do servidor deve ser verificado durante uma janela de manutenção programada.

### Parâmetros

- **--host**: endereço local de escuta do receptor Syslog (padrão: 127.0.0.1).
- **--port**: porta UDP do receptor (padrão: 5514).
- **--router**: endereço do gateway, IP permitido para mensagens Syslog e endereço do painel para monitoramento das WANs (padrão: 127.0.0.1). Com o monitor WAN habilitado, informe um IPv4 da rede privada.
- **--db-path**: caminho do banco de dados SQLite (padrão: data/netwatch.db).
- **--log-dir**: diretório dos logs (padrão: logs/).
- **--enable-wan-monitor**: habilita o monitoramento individual das WANs.
- **--wan-interval**: intervalo em segundos entre ciclos do monitor WAN (padrão: 120; mínimo: 60).
- **--wan-visible**: executa o Chrome com janela visível para diagnóstico (padrão: headless).
- **--wan1-provider** e **--wan2-provider**: nomes das operadoras associados às respectivas interfaces.

O monitor geral utiliza intervalo de 10 segundos. O worker de notificações verifica pendências a cada 5 segundos. Os intervalos são esperas entre ciclos; o tempo efetivo também inclui a duração das verificações.

## Incidentes e notificações

As possíveis transições de incidentes são:

- OPENED: abertura de incidente após confirmação da falha.
- RECOVERED: recuperação do mesmo incidente após confirmação do restabelecimento.

Exemplo de cenário: a WAN1 perde os parâmetros de rede e a WAN2 permanece online. Mesmo que a conexão geral continue saudável, o NetWatch abre um incidente específico para a WAN1.

Um alerta de abertura é criado apenas uma vez para o incidente. Se a WAN1 mudar de PARAMETERS_FAILURE para LINK_DOWN durante a mesma indisponibilidade, o incidente existente permanece aberto.

Ao confirmar a recuperação, o sistema registra o encerramento e envia outro alerta, com o mesmo ID do incidente e a duração da falha confirmada.

Exemplos de assuntos:

```text
[NetWatch] Falha na WAN1 (Operadora 1) - Incidente #1
[NetWatch] WAN1 (Operadora 1) restabelecida - Incidente #1
```

A fila de notificações é persistente e mantém a ordem das transições do mesmo incidente. Se o SMTP estiver inacessível, as mensagens pendentes podem ser enviadas posteriormente. A retentativa de falhas de transporte tem espera de 60 segundos.

A restrição de unicidade no banco evita enfileirar novamente a mesma transição. Contudo, o SMTP e o SQLite não fazem parte de uma transação única: uma interrupção entre o envio aceito pelo SMTP e a gravação do sucesso pode ocasionar uma retransmissão.

## Persistência e logs

O SQLite armazena:

- `events`: eventos Syslog recebidos.
- `wan_status`: referência das interfaces, operadoras e status recebidos via Syslog.
- `connectivity_checks`: histórico de verificações gerais.
- `connectivity_incidents`: incidentes gerais e por WAN.
- `connectivity_state`: estado das confirmações de incidentes gerais.
- `wan_checks`: histórico de consultas ativas das WANs, incluindo falhas de consulta.
- `wan_incident_state`: estado das confirmações de cada WAN.
- `notification_outbox`: fila de notificações, tentativas e resultados de envio.

Para consultar o resultado ativo das WANs, utilize `wan_checks`. A tabela `wan_status` não substitui o histórico das consultas ativas ao diagnóstico do roteador.

Exemplo de consulta SQL de incidentes:

```sql
SELECT id, scope, opening_status, opened_at, recovered_at
FROM connectivity_incidents
ORDER BY id DESC;
```

Exemplo de consulta da fila de notificações:

```sql
SELECT id, incident_id, transition, sent_at, attempt_count, last_error
FROM notification_outbox
ORDER BY id DESC;
```

O arquivo `logs/netwatch.log` possui rotação de 5 MB e até cinco arquivos de backup. O banco de dados SQLite não possui política automática de expurgo nesta versão. Planeje backups, acompanhe o crescimento do banco e proteja os arquivos de dados e logs.

## Testes

Execute a suíte completa na raiz do projeto:

```powershell
python -m unittest discover -s tests -v
```

Resultado da suíte de testes, executada com sucesso tanto no ambiente de desenvolvimento quanto no Windows Server:

```text
Ran 142 tests
OK
```

A suíte cobre os componentes de conectividade, parsing, recepção Syslog, persistência, incidentes, transporte SMTP, fila de notificações e integração do monitor das WANs. Os testes utilizam mocks e bancos temporários conforme o cenário, inclusive para reproduzir falhas, retentativas e encerramento de sessões.

Logs de erro podem aparecer durante testes que simulam falhas. O resumo final do unittest indica o resultado da suíte.

## Homologação e limitações

A versão 1.0.0 foi homologada em ambiente real e implantada em um servidor Windows Server 2016 Standard.

### Funcionalidades validadas

- Diagnóstico individual dos links em consultas consecutivas utilizando Chrome headless.
- Identificação de falha em uma WAN enquanto a conectividade geral permaneceu HEALTHY.
- Abertura e recuperação de incidentes com o mesmo identificador.
- Envio efetivo de notificações por e-mail.
- Envio para múltiplos destinatários.
- Persistência de notificações pendentes e retentativas após recuperação da conectividade.
- Prevenção de notificações duplicadas para uma mesma transição de incidente.
- Recepção e classificação de mensagens Syslog reais, incluindo eventos DHCP.
- Armazenamento dos eventos, verificações e incidentes em SQLite.
- Preservação do histórico e dos incidentes durante reinicializações da aplicação.
- Execução em segundo plano por meio do Agendador de Tarefas.
- Acesso às credenciais protegidas pela conta de execução dedicada.
- Aprovação dos 142 testes automatizados no notebook de desenvolvimento e no servidor.

### Limitações

O monitor das WANs depende da interface web do firmware homologado. Uma alteração de firmware, interface ou mecanismo de autenticação pode exigir adaptações.

O intervalo de consulta das WANs é limitado a pelo menos 60 segundos para reduzir a frequência de sessões administrativas. Em falhas recuperáveis, o monitor utiliza uma espera de pelo menos 300 segundos.

Se o encerramento da sessão for incerto ou ocorrer um erro inesperado, o monitor WAN é pausado por segurança, sem confirmar queda das operadoras nem forçar um novo login. Os demais componentes continuam em execução. Verifique o painel e os logs antes de reiniciar a aplicação.

O envio SMTP e o armazenamento do resultado no SQLite não constituem uma transação única. Uma interrupção entre essas operações pode ocasionar a retransmissão de uma notificação.

O controle individual da entrega para múltiplos destinatários ainda não está implementado.

O banco de dados não possui uma política automática de retenção ou expurgo.

A consulta ao roteador utiliza HTTP na rede local e deve ser realizada somente em uma rede administrativa confiável.

### Validações pendentes e melhorias operacionais

- Validação da inicialização automática após uma reinicialização planejada do servidor.
- Confirmação de envio de incidentes pelo SMTP com as credenciais recuperadas pelo script de produção.
- Definição de uma rotina periódica de backup e testes de restauração do banco de dados.
- Documentação de um procedimento genérico de implantação automatizada.
- Acompanhamento da configuração de isolamento do navegador e atualização controlada de suas dependências.

## Autor

Gustavo Sene Garcia
