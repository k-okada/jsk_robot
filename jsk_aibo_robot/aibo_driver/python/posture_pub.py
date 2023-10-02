#!/usr/bin/env python
import rospy
from std_msgs.msg import String
from geometry_msgs.msg import PoseStamped
import time

class postureNode():
    def __init__(self):
        self.sub = rospy.Subscriber("pose", PoseStamped, self.callback)
        self.pub = rospy.Publisher("posture_status", String, queue_size=1)
    
    def callback(self, msg):
        # rospy.loginfo("Message '{}' recieved".format(msg.pose.orientation.x))
        self.x = msg.pose.orientation.x
        self.y = msg.pose.orientation.y
        self.z = msg.pose.orientation.z
        self.w = msg.pose.orientation.w
        #rospy.loginfo("{}, {}, {}, {}".format(self.x, self.y, self.z, self.w))
        # 以下パラメータ調整部分
        if self.x > 0.6 or self.x < -0.6:
            self.publish("topple")
        else:
            self.publish("stand")
            

    def publish(self, data):
        self.pub.publish(data)
    
if __name__ == "__main__":
    rospy.init_node('test_node')

    node = postureNode()
    
    while not rospy.is_shutdown():
        rospy.sleep(0.1)

