#!/usr/bin/env bash

set -u

TYPE="A"
MODE="consistency"
TIMEOUT=5

usage() {
cat <<EOF
Usage:

check_dns_compare.sh -H hostname -T A \
  -m consistency \
  -s 8.8.8.8,9.9.9.9,1.1.1.1

check_dns_compare.sh -H hostname -T AAAA \
  -m authoritative \
  -s 8.8.8.8,9.9.9.9

Options:

-H hostname
-T record type (A, AAAA, MX, TXT ...)
-m consistency|authoritative
-s comma separated DNS server list

EOF
exit 3
}

while getopts "H:T:m:s:t:" opt; do
    case "$opt" in
        H) HOST="$OPTARG" ;;
        T) TYPE="$OPTARG" ;;
        m) MODE="$OPTARG" ;;
        s) DNSSERVERS="$OPTARG" ;;
        t) TIMEOUT="$OPTARG" ;;
        *) usage ;;
    esac
done

[[ -z "${HOST:-}" ]] && usage
[[ -z "${DNSSERVERS:-}" ]] && usage

IFS=',' read -ra SERVERS <<< "$DNSSERVERS"

declare -A RESULTS

query_dns() {
    local server="$1"

    dig @"$server" "$HOST" "$TYPE" +short +time="$TIMEOUT" +tries=1 | sed '/^$/d' | sort -u
}

find_zone() {

    local zone="$HOST"
    local soa

    while [[ "$zone" == *.* ]]; do

    	soa=$(dig +short SOA "$zone")
		
		if [[ -n "$soa" ]]; then
			echo "$zone"
			return 0
		fi

        zone="${zone#*.}"
    done

    return 1
}

########################################################################
# consistency mode
########################################################################

if [[ "$MODE" == "consistency" ]]; then

    REFERENCE=""

    for SERVER in "${SERVERS[@]}"; do

        RESULT="$(query_dns "$SERVER")"

        if [[ -z "$RESULT" ]]; then
            echo "CRITICAL - no answer from $SERVER"
            exit 2
        fi

        RESULTS["$SERVER"]="$RESULT"

        if [[ -z "$REFERENCE" ]]; then
            REFERENCE="$RESULT"
        fi
    done
    
    MISMATCHES=0

    for SERVER in "${SERVERS[@]}"; do
        if [[ "${RESULTS[$SERVER]}" != "$REFERENCE" ]]; then
        	((MISMATCHES++))
        fi
    done

    if [[ "$MISMATCHES" -eq 0 ]]; then
        echo "OK - all resolvers return identical $TYPE record(s): $REFERENCE"
        exit 0
    fi

    echo "WARNING - resolver disagreement detected | mismatches=$MISMATCHES"

    for SERVER in "${SERVERS[@]}"; do
        echo "$SERVER => ${RESULTS[$SERVER]}"
    done

    exit 1
fi

########################################################################
# authoritative mode
########################################################################

if [[ "$MODE" == "authoritative" ]]; then
	
	ZONE=$(find_zone)
	
	if [[ -z "$ZONE" ]]; then
		echo "UNKNOWN - no ZONE found"
		exit 3
	fi

	while read -r NS; do
		AUTH_IP=$(dig +short A "$NS" | head -1)
	
		[[ -z "$AUTH_IP" ]] && \
			AUTH_IP=$(dig +short AAAA "$NS" | head -1)
	
		if [[ -n "$AUTH_IP" ]]; then
			AUTH_NS="$NS"
			break
		fi
	done < <(dig +short NS "$ZONE")

    if [[ -z "$AUTH_NS" ]]; then
        AUTH_NS=$(dig "$(echo "$HOST" | sed 's/^[^.]*\.//')" NS +short | head -1)
    fi

    if [[ -z "$AUTH_NS" ]]; then
        echo "UNKNOWN - could not determine authoritative NS"
        exit 3
    fi
    
	if [[ -z "$AUTH_IP" ]]; then
		echo "UNKNOWN - cannot resolve authoritative NS $AUTH_NS"
		exit 3
	fi

    AUTH_RESULT=$(dig @"$AUTH_IP" "$HOST" "$TYPE" +short +norecurse +time="$TIMEOUT" +tries=1 | sed '/^$/d' | sort -u)

    if [[ -z "$AUTH_RESULT" ]]; then
        echo "WARNING - no authoritative $TYPE record exists"
        exit 1
    fi

    STATE=0

    for SERVER in "${SERVERS[@]}"; do

        RESULT="$(query_dns "$SERVER")"

        RESULTS["$SERVER"]="$RESULT"

        if [[ "$RESULT" != "$AUTH_RESULT" ]]; then
            STATE=1
        fi
    done

    if [[ "$STATE" -eq 0 ]]; then
    	echo "OK - all resolvers match authoritative answer | resolvers=${#SERVERS[@]} mismatches=0"
    	echo "$AUTH_NS => $AUTH_RESULT"
        exit 0
    fi

    echo "CRITICAL - authoritative mismatch"
    echo "Authoritative ($AUTH_NS) => $AUTH_RESULT"

    for SERVER in "${SERVERS[@]}"; do
        echo "$SERVER => ${RESULTS[$SERVER]}"
    done

    exit 2
fi

########################################################################
# propagation mode
########################################################################

if [[ "$MODE" == "propagation" ]]; then

    ZONE=$(find_zone)

    if [[ -z "$ZONE" ]]; then
        echo "UNKNOWN - no ZONE found"
        exit 3
    fi

    unset AUTH_NS AUTH_IP

    while read -r NS; do

        AUTH_IP=$(dig +short A "$NS" | head -1)

        [[ -z "$AUTH_IP" ]] && \
            AUTH_IP=$(dig +short AAAA "$NS" | head -1)

        if [[ -n "$AUTH_IP" ]]; then
            AUTH_NS="$NS"
            break
        fi

    done < <(dig +short NS "$ZONE")

    if [[ -z "${AUTH_NS:-}" || -z "${AUTH_IP:-}" ]]; then
        echo "UNKNOWN - could not determine authoritative NS"
        exit 3
    fi

    AUTH_RESULT=$(
        dig @"$AUTH_IP" "$HOST" "$TYPE" \
            +short +norecurse +time="$TIMEOUT" +tries=1 |
        sed '/^$/d' |
        sort -u
    )

    if [[ -z "$AUTH_RESULT" ]]; then
        echo "WARNING - no authoritative $TYPE record exists"
        exit 1
    fi

    MATCHES=0
    MISMATCHES=0

    for SERVER in "${SERVERS[@]}"; do

        RESULT="$(query_dns "$SERVER")"

        RESULTS["$SERVER"]="$RESULT"

        if [[ "$RESULT" == "$AUTH_RESULT" ]]; then
            ((MATCHES++))
        else
            ((MISMATCHES++))
        fi
    done

    if [[ "$MISMATCHES" -eq 0 ]]; then
        echo "OK - propagation complete | matches=$MATCHES mismatches=0"
        echo "Authoritative ($AUTH_NS) => $AUTH_RESULT"
        exit 0
    fi

    echo "WARNING - propagation incomplete | matches=$MATCHES mismatches=$MISMATCHES"
    echo "Authoritative ($AUTH_NS) => $AUTH_RESULT"

    for SERVER in "${SERVERS[@]}"; do

        if [[ "${RESULTS[$SERVER]}" == "$AUTH_RESULT" ]]; then
            STATUS="OK"
        else
            STATUS="STALE"
        fi

        echo "$SERVER [$STATUS] => ${RESULTS[$SERVER]}"
    done

    exit 1
fi

echo "UNKNOWN - invalid mode"
exit 3