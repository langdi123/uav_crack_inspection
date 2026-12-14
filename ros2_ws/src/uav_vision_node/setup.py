from glob import glob

from setuptools import find_packages, setup

package_name = 'uav_vision_node'

setup(
    name=package_name,
    version='0.6.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        ('share/' + package_name + '/worlds', glob('worlds/*.world')),
        ('share/' + package_name + '/launch', glob('launch/*.launch.py')),
        ('share/' + package_name + '/docs', glob('docs/*.md')),
        (
            'share/' + package_name + '/models/iris_inspection_camera',
            glob('models/iris_inspection_camera/*'),
        ),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='gty',
    maintainer_email='gty@todo.todo',
    description='ROS2/PX4/Gazebo bridge crack inspection mission package',
    license='TODO: License declaration',
    extras_require={
        'test': [
            'pytest',
        ],
    },
    entry_points={
        'console_scripts': [
            'planner = uav_vision_node.planner:main',
            'gazebo_flight_driver = uav_vision_node.gazebo_flight_driver:main',
            'inspection_analyzer = uav_vision_node.inspection_analyzer:main',
            'carrot_visualizer = uav_vision_node.carrot_visualizer:main',
            'flight_experiment_recorder = uav_vision_node.flight_experiment_recorder:main',
        ],
    },
)
