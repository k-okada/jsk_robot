#!/bin/bash

source ~/catkin_ws/devel/setup.bash

function send_message {
    rostopic pub -1 /google_chat_ros/message_activity google_chat_ros/MessageEvent '{space: {name: "spaces/AAAAoTwLBL0"}, message: {text: "@Wasabi 日記"}}'
}

CURRENTTIME=$(date +%H:%M)
FILE=~/.make_diray.log
STATUS=$(find $FILE -mtime -23)

echo "current time : $CURRENTTIME"
echo "file status  : $STATUS"

# if we're around 20:00, call message
if [[ "19:30" < "$CURRENTTIME" ]] && [[ "$CURRENTTIME" < "20:31" ]]; then
    echo "force execute message event"
    send_message
elif [[ "$STATUS" ]]; then
    # if file is touched with in last 23 hours, we skip
    echo "file is touched with in least 23 hours"
else
    send_message
fi

touch $FILE

