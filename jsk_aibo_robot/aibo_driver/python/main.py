#!/usr/bin/env python
import rospy
from std_msgs.msg import String
from geometry_msgs.msg import AccelStamped
import execute_action_api as eaa
import accel_pub
import action_pub
import posture_pub
import time




if __name__ == "__main__":
    rospy.init_node('aibo_action_node')

    accel_node = accel_pub.accelNode()
    action_node = action_pub.actionNode()
    posture_node = posture_pub.postureNode()
    while not rospy.is_shutdown():
        rospy.sleep(0.1)
