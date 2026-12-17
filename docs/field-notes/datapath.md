# 虚拟网络 · 核对实际转发路径

## 两条常见路径

- 普通虚拟网卡示例：Guest virtio 网卡 → 宿主机 TAP → Linux Bridge → 对端端口。跨主机时可能经 VXLAN 隧道。同机本地单播通常无需封装。
- 用户态加速示例：Guest virtio 网卡 → 共享内存队列 → OVS 用户态转发 → DPDK 管理的网口。vhost-user 用 Unix 套接字协商队列与共享内存。不能把套接字简单理解为所有业务帧的传输通道。

OVN 描述逻辑网络，OVS 执行交换转发。Geneve 与 VXLAN 是隧道封装方式。看到控制器已连接，不足以证明流量走了某种隧道或加速路径。

## 只读核对顺序

在测试宿主机核对运行中 VM 的网卡配置。用 `virsh domiflist VM名称` 按 Guest MAC 对应接口。普通桥接场景用 `bridge link` 看宿主机网桥端口，OVS 场景用 `ovs-vsctl show` 查实际桥和端口。两套命令对应不同后端。

在支持 DPDK 的 OVS 上，`ovs-vsctl get Open_vSwitch . dpdk_initialized` 检查初始化，`ovs-appctl dpif-netdev/pmd-stats-show` 查看轮询线程统计。初始化成功只能证明能力可用。比较独立流量窗口内对应端口与线程计数的增量，排查背景流量。命令不受支持时先核对版本和后端。

## 如何设计公平的对比

固定主机、NUMA 拓扑、核数预算、队列、MTU、流量方向与包长。分别记录吞吐、每秒包数、丢包率、尾时延及 CPU 占用。轮询线程会主动占用 CPU，需要报告额外核数。没有实际对照数据时只报告路径核对情况。
