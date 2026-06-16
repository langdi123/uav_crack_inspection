import rclpy
from rclpy.node import Node
from px4_msgs.msg import OffboardControlMode, TrajectorySetpoint, VehicleCommand

class PathPlannerNode(Node):
    def __init__(self):
        super().__init__('path_planner')

        # 1. 创建发布者 (向飞控发送指令)
        self.offboard_ctrl_mode_pub = self.create_publisher(OffboardControlMode, '/fmu/in/offboard_control_mode', 10)
        self.trajectory_setpoint_pub = self.create_publisher(TrajectorySetpoint, '/fmu/in/trajectory_setpoint', 10)
        self.vehicle_command_pub = self.create_publisher(VehicleCommand, '/fmu/in/vehicle_command', 10)

        # 2. 设置定时器 (PX4要求心跳包频率必须大于2Hz，我们设为10Hz)
        self.timer = self.create_timer(0.1, self.timer_callback)
        self.offboard_setpoint_counter = 0

    def timer_callback(self):
        # 发送 Offboard 心跳信号 (告诉飞控我们要控制位置)
        msg = OffboardControlMode()
        msg.position = True
        msg.velocity = False
        msg.acceleration = False
        msg.attitude = False
        msg.body_rate = False
        msg.timestamp = int(self.get_clock().now().nanoseconds / 1000)
        self.offboard_ctrl_mode_pub.publish(msg)

        # 发送目标轨迹点 (XYZ 采用 NED 坐标系：北-东-地)
        # 注意：Z轴朝下，所以 -5.0 代表向上飞 5 米！
        sp = TrajectorySetpoint()
        sp.position = [0.0, 0.0, -5.0]  # 起飞到正上方5米处悬停
        sp.yaw = 0.0                    # 机头朝北
        sp.timestamp = int(self.get_clock().now().nanoseconds / 1000)
        self.trajectory_setpoint_pub.publish(sp)

        # 必须先发送几个目标点，飞控才允许切换到 Offboard 模式
        if self.offboard_setpoint_counter == 10:
            self.get_logger().info('切换到 Offboard 模式并解锁起飞！')
            # 发送切换模式命令 (6 代表 Offboard)
            self.publish_vehicle_command(VehicleCommand.VEHICLE_CMD_DO_SET_MODE, 1.0, 6.0)
            # 发送解锁命令
            self.publish_vehicle_command(VehicleCommand.VEHICLE_CMD_COMPONENT_ARM_DISARM, 1.0)

        if self.offboard_setpoint_counter < 11:
            self.offboard_setpoint_counter += 1

    def publish_vehicle_command(self, command, param1=0.0, param2=0.0):
        msg = VehicleCommand()
        msg.command = command
        msg.param1 = param1
        msg.param2 = param2
        msg.target_system = 1
        msg.target_component = 1
        msg.source_system = 1
        msg.source_component = 1
        msg.from_external = True
        msg.timestamp = int(self.get_clock().now().nanoseconds / 1000)
        self.vehicle_command_pub.publish(msg)

def main(args=None):
    rclpy.init(args=args)
    node = PathPlannerNode()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()

if __name__ == '__main__':
    main()