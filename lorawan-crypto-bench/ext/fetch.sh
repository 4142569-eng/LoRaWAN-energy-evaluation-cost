#!/bin/sh
# Third-party code is not redistributed here; fetch the exact revisions used in the paper.
set -e
cd "$(dirname "$0")"
[ -d LoRaMac-node ] || git clone -q --depth 1 -b v4.7.1 https://github.com/Lora-net/LoRaMac-node
[ -d ascon-c ] || { git clone -q https://github.com/ascon/ascon-c && git -C ascon-c checkout -q 446347f21b209f3921c65ece70027c366cbe1693; }
[ -d ascon-c-v1.2.8 ] || git clone -q --depth 1 -b v1.2.8 https://github.com/ascon/ascon-c ascon-c-v1.2.8
