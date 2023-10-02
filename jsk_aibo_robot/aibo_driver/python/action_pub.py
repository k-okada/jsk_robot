#!/usr/bin/env python
import rospy
from std_msgs.msg import String
from geometry_msgs.msg import AccelStamped
import execute_action_api as eaa
import time

class actionNode():
    def __init__(self):
        self.sub = rospy.Subscriber("accel_status", String, self.callback)
        self.action_pub = rospy.Publisher("action_status", String, queue_size=1)
        self.start = time.time()
    
    def callback(self, msg):
        self.accel = msg.data
        self.count = time.time() - self.start
        ## move_startが送られてくるか、120秒に1回aiboのstatusを問い合わせる
        if self.accel == 'move start' or self.count > 120:
            self.action_publish()
            
    def action_publish(self):
        action = "posture_status"
        arguments = ""
        posture_status = eaa.do_action(action,arguments)
        result = posture_status["result"]["posture_status"]["body"]
        rospy.loginfo("result:{}".format(result))
        self.action_pub.publish(result)
        self.start = time.time()
    
if __name__ == "__main__":
    rospy.init_node('action_node')

    node = actionNode()
    
    while not rospy.is_shutdown():
        rospy.sleep(0.1)

