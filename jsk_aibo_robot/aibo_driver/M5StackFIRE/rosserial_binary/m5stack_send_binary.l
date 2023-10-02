(ros::load-ros-manifest "roseus")
(ros::load-ros-manifest "std_msgs")

(ros::roseus "m5stack_send_binary" :anonymous nil)

(ros::advertise "byte_array" std_msgs::ByteMultiArray 1)
(format t "; Please input string~%")

(while (ros::ok)
  (setq send-str (read-line))
  (setq byte-array-list (list))

  (dotimes (i (length send-str))
    (push (elt send-str i) byte-array-list))

  (setq byte-array-list (reverse byte-array-list))

  (setq msg (instance std_msgs::ByteMultiArray :init))
  (send msg :data byte-array-list)
  (ros::publish "byte_array" msg)
  )

(ros::roseus "shutdown")
(exit)
