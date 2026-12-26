"""Manual TV check: reads volume only, never modifies it."""
import os
from astun_config import ROOT

def main():
    import panasonic_viera
    address = os.getenv("VIERA_TV_IP")
    if not address:
        raise SystemExit("Set VIERA_TV_IP in .env.")
    rc = panasonic_viera.RemoteControl(address)
    print(f"Current volume: {rc.get_volume()}")

if __name__ == "__main__":
    main()
