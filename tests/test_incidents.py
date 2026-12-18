import unittest

from app.classifier import ConnectivityStatus

from app.incidents import (
    IncidentState,
    IncidentTransition,
    evaluate_incident
)


class TestIncidents(unittest.TestCase):


    def test_healthy_connectivity(self):

        state = IncidentState()

        new_state, transition = evaluate_incident(
            state,
            ConnectivityStatus.HEALTHY
        )

        self.assertEqual(new_state, IncidentState())
        self.assertIsNone(transition)

    def test_transient_failure(self):

        state = IncidentState()

        state, transition = evaluate_incident(
            state,
            ConnectivityStatus.INTERNET_FAILURE
        )

        self.assertFalse(state.is_open)
        self.assertEqual(state.failure_count, 1)
        self.assertIsNone(transition)

        state, transition = evaluate_incident(
            state,
            ConnectivityStatus.HEALTHY
        )

        self.assertEqual(state, IncidentState())
        self.assertIsNone(transition)

    def test_opens_after_two_failures(self):

        state = IncidentState()

        state, transition = evaluate_incident(
            state,
            ConnectivityStatus.INTERNET_FAILURE
        )

        self.assertIsNone(transition)

        state, transition = evaluate_incident(
            state,
            ConnectivityStatus.INTERNET_FAILURE
        )

        self.assertTrue(state.is_open)

        self.assertEqual(
            transition,
            IncidentTransition.OPENED
        )

    def test_does_not_duplicate_open_incident(self):

        state = IncidentState(is_open=True)

        state, transition = evaluate_incident(
            state,
            ConnectivityStatus.INTERNET_FAILURE
        )

        self.assertTrue(state.is_open)
        self.assertIsNone(transition)

    def test_recovers_after_two_healthy_checks(self):

        state = IncidentState(is_open=True)

        state, transition = evaluate_incident(
            state,
            ConnectivityStatus.HEALTHY
        )

        self.assertTrue(state.is_open)
        self.assertEqual(state.healthy_count, 1)
        self.assertIsNone(transition)

        state, transition = evaluate_incident(
            state,
            ConnectivityStatus.HEALTHY
        )

        self.assertEqual(state, IncidentState())

        self.assertEqual(
            transition,
            IncidentTransition.RECOVERED
        )

    def test_interrupted_recovery(self):

        state = IncidentState(
            is_open=True,
            healthy_count=1
        )

        state, transition = evaluate_incident(
            state,
            ConnectivityStatus.INTERNET_FAILURE
        )

        self.assertTrue(state.is_open)
        self.assertEqual(state.healthy_count, 0)
        self.assertIsNone(transition)

    def test_unknown_preserves_incident_state(self):

        cases = [
            IncidentState(failure_count=1),
            IncidentState(
                is_open=True,
                healthy_count=1
            )
        ]

        for initial_state in cases:

            with self.subTest(state=initial_state):

                state, transition = evaluate_incident(
                    initial_state,
                    ConnectivityStatus.UNKNOWN
                )

                self.assertEqual(
                    state.is_open,
                    initial_state.is_open
                )

                self.assertEqual(state.failure_count, 0)
                self.assertEqual(state.healthy_count, 0)
                self.assertIsNone(transition)

if __name__ == "__main__":
    unittest.main()