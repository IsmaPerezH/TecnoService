import os
import librouteros


def main():
    host = os.getenv("MIKROTIK_HOST", "192.168.10.1")
    usuario = os.getenv("MIKROTIK_USER", "admin")
    clave = os.getenv("MIKROTIK_PASSWORD", "")
    puerto = int(os.getenv("MIKROTIK_PORT", "8728"))
    api = librouteros.connect(
        host=host,
        username=usuario,
        password=clave,
        port=puerto,
        timeout=5.0,
    )
    print(f"Conectado a MikroTik {host}")
    print("Resource:", list(api(cmd="/system/resource/print")))
    print("Identity:", list(api(cmd="/system/identity/print")))
    print("Interfaces:", [(i.get("name"), i.get("type")) for i in api(cmd="/interface/print")])
    print("Bridges:", list(api(cmd="/interface/bridge/print")))
    print("IP Addresses:", list(api(cmd="/ip/address/print")))
    print("Queue Types:", [q.get("name") for q in api(cmd="/queue/type/print")])
    print("Simple Queues:", len(list(api(cmd="/queue/simple/print"))))
    print("Firewall Filter:", list(api(cmd="/ip/firewall/filter/print")))
    print("Firewall NAT:", list(api(cmd="/ip/firewall/nat/print")))
    print("Address Lists:", list(api(cmd="/ip/firewall/address-list/print")))
    api.close()


if __name__ == "__main__":
    main()
