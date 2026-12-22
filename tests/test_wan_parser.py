import unittest

from app.wan_parser import (
    WanStatus,
    WanParseError,
    parse_online_detection
)

SAMPLE_HTML = """
<script>

var diaOnlineListPara = new Array(
    "wan1", "enablemanual",
    "1.1.1.1", "8.8.8.8",
    "wanconn_fail_dial",
    "disable", "0.0.0.0", "0.0.0.0",
    "wanconn_no_dial",

    "wan2", "enablemanual",
    "1.1.1.1", "8.8.8.8",
    "wanconn_ok",
    "disable", "0.0.0.0", "0.0.0.0",
    "wanconn_no_dial",

    0, 0
);

var diaOnlinePara = new Array(
    2, 9, 2, 0, 0, 0, 0
);

</script>
"""

class TestWanParser(unittest.TestCase):

    def test_parse_wan_status(self):

        # Act
        observations = parse_online_detection(
            SAMPLE_HTML
        )

        # Assert
        self.assertEqual(len(observations), 2)

        self.assertEqual(
            observations["WAN1"].status,
            WanStatus.PARAMETERS_FAILURE
        )

        self.assertEqual(
            observations["WAN2"].status,
            WanStatus.ONLINE
        )

        self.assertEqual(
            observations["WAN1"].raw_status,
            "wanconn_fail_dial"
        )

    def test_status_mapping(self):

        cases = {
            "wanconn_ok": WanStatus.ONLINE,
            "wanconn_fail_phy": WanStatus.LINK_DOWN,
            "wanconn_fail_dial": WanStatus.PARAMETERS_FAILURE,
            "wanconn_fail_icmp": WanStatus.DETECTION_FAILURE,
            "wanconn_fail_dns": WanStatus.DNS_FAILURE,
            "wanconn_fail_pdis": WanStatus.PORT_DISABLED,
            "unexpected_status": WanStatus.UNKNOWN
        }

        for raw_status, expected_status in cases.items():

            with self.subTest(raw_status=raw_status):

                html = SAMPLE_HTML.replace(
                    "wanconn_fail_dial",
                    raw_status
                )

                observations = parse_online_detection(html)

                self.assertEqual(
                    observations["WAN1"].status,
                    expected_status
                )

    def test_detection_disabled(self):

        html = SAMPLE_HTML.replace(
            '"wan1", "enablemanual"',
            '"wan1", "disable"'
        )

        observations = parse_online_detection(html)

        self.assertEqual(
            observations["WAN1"].status,
            WanStatus.DETECTION_DISABLED
        )

    def test_invalid_html(self):

        html = "<html>Login required</html>"

        with self.assertRaises(WanParseError):
            parse_online_detection(html)

if __name__ == "__main__":
    unittest.main()