#!/usr/bin/env python

import rospy
import logging
from aibo_driver.msg import *

def cb_status(msg):
    rospy.loginfo("{}: {}".format(msg._connection_header['topic'], msg.status))

def cb_object(msg):
    rospy.loginfo("{}:".format(msg._connection_header['topic']))
    for state in msg.status:
        rospy.loginfo("  {} {} {} {}".format(state.name, state.visible, state.direction, state.distance))

def cb_pawpad(msg):
    rospy.loginfo("{}:".format(msg._connection_header['topic']))
    rospy.loginfo("  front_right : {} {}".format(msg.front_right_pressed, msg.front_right_pressed_sec))
    rospy.loginfo("  back_right  : {} {}".format(msg.back_right_pressed, msg.back_right_pressed_sec))
    rospy.loginfo("  front_lift  : {} {}".format(msg.front_left_pressed, msg.front_left_pressed_sec))
    rospy.loginfo("  back_lift   : {} {}".format(msg.back_left_pressed, msg.back_left_pressed_sec))

rospy.init_node('aibo_status_client')
rospy.Subscriber('/aibo_driver/biting_status', BoolStatus, cb_status)
rospy.Subscriber('/aibo_driver/body_touched_status', StringStatus, cb_status)
rospy.Subscriber('/aibo_driver/found_objects_status', ObjectStatusArray, cb_object)
rospy.Subscriber('/aibo_driver/hungry_status', StringStatus, cb_status)
rospy.Subscriber('/aibo_driver/name_called_status', ObjectStatus, cb_object)
rospy.Subscriber('/aibo_driver/paw_pads_status', PawPadsStatus, cb_pawpad)
rospy.Subscriber('/aibo_driver/posture_status', StringStatus, cb_status)
rospy.Subscriber('/aibo_driver/sleepy_status', StringStatus, cb_status)
rospy.Subscriber('/aibo_driver/voice_command_status', ObjectStatus, cb_object)

rospy.spin()

