from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    return LaunchDescription([
        Node(
            package='aibo_apps',
            executable='aibo_apps_dispatcher',
            name='aibo_apps_dispatcher',
            output='screen',
        ),
    ])
