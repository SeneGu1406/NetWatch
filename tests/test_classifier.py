import unittest

from app.connectivity import ConnectivityResult
from app.classifier import (
    ConnectivityStatus,
    classify_connectivity
)
from itertools import product


class TestConnectivityClassifier(unittest.TestCase):

    def test_healthy_connectivity(self):

        # Arrange
        result = ConnectivityResult(
            gateway=True,
            internet_ping=True,
            dns=True,
            https=True
        )

        # Act
        status = classify_connectivity(result)

        # Assert
        self.assertEqual(
            status,
            ConnectivityStatus.HEALTHY
        )


    def test_lan_failure(self):
        # Arrange
        result = ConnectivityResult(
            gateway=False,
            internet_ping=False,
            dns=False,
            https=False
        )

        # Act
        status = classify_connectivity(result)

        # Assert
        self.assertEqual(
            status,
            ConnectivityStatus.LAN_FAILURE
        )


    def test_internet_failure(self):
        # Arrange
        result = ConnectivityResult(
            gateway=True,
            internet_ping=False,
            dns=False,
            https=False
        )

        # Act
        status = classify_connectivity(result)

        # Assert
        self.assertEqual(
            status,
            ConnectivityStatus.INTERNET_FAILURE
        )


    def test_dns_failure(self):
        # Arrange
        result = ConnectivityResult(
            gateway=True,
            internet_ping=True,
            dns=False,
            https=False
        )

        # Act
        status = classify_connectivity(result)

        # Assert
        self.assertEqual(
            status,
            ConnectivityStatus.DNS_FAILURE
        )


    def test_https_failure(self):
        # Arrange
        result = ConnectivityResult(
            gateway=True,
            internet_ping=True,
            dns=True,
            https=False
        )

        # Act
        status = classify_connectivity(result)

        # Assert
        self.assertEqual(
            status,
            ConnectivityStatus.HTTPS_FAILURE
        )


    def test_degraded_connectivity(self):
        # Arrange
        result = ConnectivityResult(
            gateway=True,
            internet_ping=False,
            dns=True,
            https=True
        )

        # Act
        status = classify_connectivity(result)

        # Assert
        self.assertEqual(
            status,
            ConnectivityStatus.DEGRADED
        )


    def test_unknown_connectivity(self):
        # Arrange
        result = ConnectivityResult(
            gateway=None,
            internet_ping=None,
            dns=False,
            https=False
        )

        # Act
        status = classify_connectivity(result)

        # Assert
        self.assertEqual(
            status,
            ConnectivityStatus.UNKNOWN
        )

    def test_unclassified_connectivity(self):

        # Arrange
        result = ConnectivityResult(
            gateway=None,
            internet_ping=None,
            dns=True,
            https=False
        )

        # Act
        status = classify_connectivity(result)

        # Assert
        self.assertEqual(
            status,
            ConnectivityStatus.UNKNOWN
        )


    def test_all_combinations_return_valid_status(self):

        # Arrange
        combinations = product(
            [True, False, None],
            [True, False, None],
            [True, False],
            [True, False]
        )

        for gateway, internet_ping, dns, https in combinations:

            with self.subTest(
                gateway=gateway,
                internet_ping=internet_ping,
                dns=dns,
                https=https
            ):

                result = ConnectivityResult(
                    gateway=gateway,
                    internet_ping=internet_ping,
                    dns=dns,
                    https=https
                )

                # Act
                status = classify_connectivity(result)

                # Assert
                self.assertIsInstance(
                    status,
                    ConnectivityStatus
                )


    def test_gateway_failure_with_external_connectivity(self):

        # Arrange
        result = ConnectivityResult(
            gateway=False,
            internet_ping=True,
            dns=True,
            https=True
        )

        # Act
        status = classify_connectivity(result)

        # Assert
        self.assertEqual(
            status,
            ConnectivityStatus.DEGRADED
        )

    def test_dns_failure_with_https_available (self):

        # Arrange
        result = ConnectivityResult(
            gateway=True,
            internet_ping=True,
            dns=False,
            https=True
        )

        # Act
        status = classify_connectivity(result)

        # Assert
        self.assertEqual(
            status,
            ConnectivityStatus.DEGRADED
        )

    def test_ping_execution_error_with_https_available (self):
        # Arrange
        result = ConnectivityResult(
            gateway=True,
            internet_ping=None,
            dns=True,
            https=True
        )

        # Act
        status = classify_connectivity(result)

        # Assert
        self.assertEqual(
            status,
            ConnectivityStatus.DEGRADED
        )

    def test_all_combinations_expected_status(self):

        # Arrange
        cases = [
            (True, True, True, True, ConnectivityStatus.HEALTHY),
            (True, True, True, False, ConnectivityStatus.HTTPS_FAILURE),
            (True, True, False, True, ConnectivityStatus.DEGRADED),
            (True, True, False, False, ConnectivityStatus.DNS_FAILURE),
            (True, False, True, True, ConnectivityStatus.DEGRADED),
            (True, False, True, False, ConnectivityStatus.UNKNOWN),
            (True, False, False, True, ConnectivityStatus.DEGRADED),
            (True, False, False, False, ConnectivityStatus.INTERNET_FAILURE),
            (True, None, True, True, ConnectivityStatus.DEGRADED),
            (True, None, True, False, ConnectivityStatus.UNKNOWN),
            (True, None, False, True, ConnectivityStatus.DEGRADED),
            (True, None, False, False, ConnectivityStatus.UNKNOWN),
            (False, True, True, True, ConnectivityStatus.DEGRADED),
            (False, True, True, False, ConnectivityStatus.DEGRADED),
            (False, True, False, True, ConnectivityStatus.DEGRADED),
            (False, True, False, False, ConnectivityStatus.DEGRADED),
            (False, False, True, True, ConnectivityStatus.DEGRADED),
            (False, False, True, False, ConnectivityStatus.UNKNOWN),
            (False, False, False, True, ConnectivityStatus.DEGRADED),
            (False, False, False, False, ConnectivityStatus.LAN_FAILURE),
            (False, None, True, True, ConnectivityStatus.DEGRADED),
            (False, None, True, False, ConnectivityStatus.UNKNOWN),
            (False, None, False, True, ConnectivityStatus.DEGRADED),
            (False, None, False, False, ConnectivityStatus.UNKNOWN),
            (None, True, True, True, ConnectivityStatus.DEGRADED),
            (None, True, True, False, ConnectivityStatus.DEGRADED),
            (None, True, False, True, ConnectivityStatus.DEGRADED),
            (None, True, False, False, ConnectivityStatus.DEGRADED),
            (None, False, True, True, ConnectivityStatus.DEGRADED),
            (None, False, True, False, ConnectivityStatus.UNKNOWN),
            (None, False, False, True, ConnectivityStatus.DEGRADED),
            (None, False, False, False, ConnectivityStatus.UNKNOWN),
            (None, None, True, True, ConnectivityStatus.DEGRADED),
            (None, None, True, False, ConnectivityStatus.UNKNOWN),
            (None, None, False, True, ConnectivityStatus.DEGRADED),
            (None, None, False, False, ConnectivityStatus.UNKNOWN)
        ]

        self.assertEqual(len(cases), 36)

        expected_combinations = set(product(
            [True, False, None],
            [True, False, None],
            [True, False],
            [True, False]
        ))

        actual_combinations = set()

        for case in cases:
            actual_combinations.add(case[:4])

        self.assertEqual(
            actual_combinations,
            expected_combinations
        )

        for gateway, internet_ping, dns, https, expected_status in cases:

            with self.subTest(
                gateway=gateway,
                internet_ping=internet_ping,
                dns=dns,
                https=https
            ):

                result = ConnectivityResult(
                    gateway=gateway,
                    internet_ping=internet_ping,
                    dns=dns,
                    https=https
                )

                # Act
                status = classify_connectivity(result)

                # Assert
                self.assertEqual(status, expected_status)

if __name__ == "__main__":
    unittest.main()