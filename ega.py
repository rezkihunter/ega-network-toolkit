import sys
from network.ping import ping


def main():
    if len(sys.argv) < 2:
        print("Usage:")
        print("  python ega.py ping <host>")
        return

    command = sys.argv[1]

    if command == "ping":
        if len(sys.argv) < 3:
            print("Usage: python ega.py ping <host>")
            return

        host = sys.argv[2]
        ping(host)

    else:
        print(f"Unknown command: {command}")


if __name__ == "__main__":
    main()
