#!/usr/bin/env python
import rospy
from std_msgs.msg import String
from geometry_msgs.msg import AccelStamped
import execute_action_api as eaa
import time

class accelNode():
    def __init__(self):
        self.sub = rospy.Subscriber("accel", AccelStamped, self.callback)
        self.accel_pub = rospy.Publisher("accel_status", String, queue_size=1)
    
    def callback(self, msg):
        # rospy.loginfo("Message '{}' recieved".format(msg.pose.orientation.x))
        self.x = msg.accel.linear.x
        self.y = msg.accel.linear.y
        self.z = msg.accel.linear.z
        if abs(self.x) > 0.8 or abs(self.y) > 0.9:
            rospy.loginfo("{}, {}, {}".format(self.x, self.y, self.z))
        # 以下パラメータ調整部分
        if abs(self.x) > 0.8 or abs(self.y) > 0.9 or abs(self.z) > 1.3:
            self.accel_publish("move start")
        else:
            self.accel_publish("stop")
            

    def accel_publish(self, data):
        self.accel_pub.publish(data)
    
if __name__ == "__main__":
    rospy.init_node('accel_node')

    node = accelNode()
    
    while not rospy.is_shutdown():
        rospy.sleep(0.1)

