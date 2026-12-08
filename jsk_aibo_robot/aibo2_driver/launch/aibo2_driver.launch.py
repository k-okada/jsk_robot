from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument(
            'language', default_value='ja-JP',
            description="speech recognition language, passed to /perception/speech/switch_language at startup (e.g. 'ja-JP', 'en-US')"),
        DeclareLaunchArgument(
            'spinal_reflex', default_value='true',
            description='enable (true) / disable (false) aibo-sdk spinal reflex at startup, via /intention/spinal_reflex/enable'),
        DeclareLaunchArgument(
            'idling_motion', default_value='true',
            description='enable (true) / disable (false) aibo-sdk idling motion at startup, via /intention/motion_sommelier/enable'),
        # One process hosting several Node instances (every *_bridge.py under
        # src/aibo2_driver/), each with its own name set in its own __init__
        # -- do NOT pass name= here, it would remap every node in the
        # process to the same name via __node:=, colliding all of them.
        Node(
            package='aibo2_driver',
            executable='aibo2_driver',
            output='screen',
            parameters=[{
                'language': LaunchConfiguration('language'),
                'spinal_reflex': LaunchConfiguration('spinal_reflex'),
                'idling_motion': LaunchConfiguration('idling_motion'),
            }],
        ),
        # Separate process: summarizes CPU/GPU/temp/battery/subsystem/sensor
        # health onto /diagnostics (see README's Dashboard section).
        Node(
            package='aibo2_driver',
            executable='status_dashboard.py',
            output='screen',
        ),
        # diagnostic_aggregator: rolls /diagnostics up into /diagnostics_agg,
        # which rqt_robot_monitor needs (rqt_runtime_monitor reads raw
        # /diagnostics directly and doesn't need this). Requires
        # ros-jazzy-diagnostic-aggregator (apt, needs sudo) -- see README's
        # Dashboard section.
        Node(
            package='diagnostic_aggregator',
            executable='aggregator_node',
            output='screen',
            parameters=[PathJoinSubstitution([
                FindPackageShare('aibo2_driver'), 'config', 'diagnostic_analyzers.yaml',
            ])],
        ),
    ])
