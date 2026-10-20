# 同步单端口RAM

该模块演示FPGA片上RAM的基本接口：时钟上升沿时，如果`we=1`就把`wdata`写入`addr`；同一个时钟过程把地址对应数据送入`rdata`寄存器。因此读取不是组合逻辑立即返回，而具有同步时序。

参数`AW`决定地址位宽和深度`2^AW`，`DW`决定每个存储单元的数据宽度。实际CNN会使用更多RAM bank和多个读端口，本模块先让你掌握最基础的请求—返回关系。

```bat
xvlog --sv sync_single_port_ram.sv tb_sync_single_port_ram.sv
xelab tb_sync_single_port_ram -s ram_sim
xsim ram_sim -runall
```
