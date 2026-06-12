#!/usr/bin/env bash

PLUGIN="./check_dns_compare.sh"

HOSTS=(
    "shikon-no-tama.dynv6.net"
    "u3129183.ddns.adg.de"
)

TYPES=(
    "A"
    "AAAA"
)

MODES=(
    "consistency"
    "authoritative"
    "propagation"
    
)

DNSSERVERS="192.168.0.10,192.168.0.8,8.8.8.8,9.9.9.9,1.1.1.1"

for HOST in "${HOSTS[@]}"; do
    for TYPE in "${TYPES[@]}"; do
        for MODE in "${MODES[@]}"; do

            echo
            echo "================================================================="
            echo "HOST : $HOST"
            echo "TYPE : $TYPE"
            echo "MODE : $MODE"
            echo "================================================================="

            "$PLUGIN" \
                -H "$HOST" \
                -T "$TYPE" \
                -m "$MODE" \
                -s "$DNSSERVERS"

            RC=$?

            echo
            echo "Returncode: $RC"

            case "$RC" in
                0) echo "Status: OK" ;;
                1) echo "Status: WARNING" ;;
                2) echo "Status: CRITICAL" ;;
                3) echo "Status: UNKNOWN" ;;
                *) echo "Status: INVALID ($RC)" ;;
            esac

            echo
            sleep 1

        done
    done
done