"""Keep Python verification traffic on loopback after dependencies are installed."""

from ipaddress import ip_address
import socket
import sys


def restrict_network(event, args):
    if event == "socket.connect":
        sock, address = args
        if sock.family not in (socket.AF_INET, socket.AF_INET6):
            return
        host = address[0]
    elif event == "socket.getaddrinfo":
        host = args[0]
    else:
        return
    if host in ("localhost", None):
        return
    try:
        if ip_address(host).is_loopback:
            return
    except ValueError:
        pass
    raise OSError("External connections are disabled during PR verification")


sys.addaudithook(restrict_network)
