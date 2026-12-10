import socket
import time


HOST = "127.0.0.1"
PORT = 5514


messages = [

    "<13> NetWatch Test: DHCP Server allocated IP address",

    "<12> NetWatch Test: WAN1 is offline",

    "<13> NetWatch Test: WAN2 is online",

    "<13> NetWatch Test: WAN1 is online"

]


with socket.socket(
    socket.AF_INET,
    socket.SOCK_DGRAM
) as client:

    for message in messages:

        client.sendto(
            message.encode("utf-8"),
            (HOST, PORT)
        )

        print(f"Mensagem enviada: {message}")

        time.sleep(2)