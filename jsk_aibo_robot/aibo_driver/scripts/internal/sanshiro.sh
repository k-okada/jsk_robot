#!/bin/bash

SSID=sanshiro
PASSWORD=ZnkLM2TS9aB4r

# show message
echo "Run $0 at $(date)"

# check if ping works
COUNT=0

function get_status {
    eval "$1='$(sudo nmcli |  grep ^wlan0: | sed s/^wlan0:\\s*// )'"
}


while [[ $COUNT -lt 4 ]]; do
    echo "Try $COUNT/6..."
    get_status STATUS
    echo "wlan0 status : $STATUS"
    # if ifconfig | grep -A3 wlan0 | grep 133 ; then
    # 	break
    # fi
    if [[ $STATUS == "connected"* ]]; then
	exit
    elif [[ $STATUS == "connecting"* ]]; then
	echo "waiting...."
    else
	if [ $((COUNT%2)) -eq 0 ] ; then
	    set -x
	    sudo ifconfig wlan0 down
	    sleep 3
	    sudo ifconfig wlan0 up
	    set +x
	else
	    set -x
	    sudo nmcli r wifi on
	    sleep 1
	    sudo nmcli dev wifi
	    sleep 1
	    sudo nmcli dev wifi connect $SSID password $PASSWORD ifname wlan0
	    sleep 3
	    set +x
	fi
    fi
    COUNT=$(($COUNT+1))
    sleep 5
done
