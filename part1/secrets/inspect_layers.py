"""Read each layer and config of a local docker save archive separately."""

import argparse
import json
import tarfile
from pathlib import Path


def contains(stream, needle):
    tail = b""
    while chunk := stream.read(1024 * 1024):
        window = tail + chunk
        if needle in window:
            return True
        tail = window[-(len(needle) - 1):] if len(needle) > 1 else b""
    return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive")
    parser.add_argument("--token-file", default="secret.txt")
    parser.add_argument("--expect", choices=("present", "absent"), required=True)
    args = parser.parse_args()
    token = Path(args.token_file).read_bytes().strip()
    if not token:
        parser.error("The disposable example token must be nonempty")
    found = False
    with tarfile.open(args.archive, "r:*") as archive:
        images = json.load(archive.extractfile("manifest.json"))
        for image in images:
            config = image["Config"]
            with archive.extractfile(config) as stream:
                config_match = contains(stream, token)
            print(f"Config {config}: token {'found' if config_match else 'absent'}")
            found |= config_match
            for index, layer in enumerate(image["Layers"], 1):
                matches = []
                whiteouts = []
                with archive.extractfile(layer) as blob, tarfile.open(fileobj=blob, mode="r|*") as fs:
                    for member in fs:
                        if Path(member.name).name == ".wh.secret.txt":
                            whiteouts.append(member.name)
                        if member.isfile():
                            with fs.extractfile(member) as stream:
                                if contains(stream, token):
                                    matches.append(member.name)
                print(f"Layer {index:02d}: {layer}")
                for member in matches:
                    print(f"  Disposable token found in {member}: {token.decode('utf-8')}")
                for member in whiteouts:
                    print(f"  Whiteout: {member}")
                found |= bool(matches)
    result = "present" if found else "absent"
    print(f"Result: {result}")
    return int(result != args.expect)


if __name__ == "__main__":
    raise SystemExit(main())
