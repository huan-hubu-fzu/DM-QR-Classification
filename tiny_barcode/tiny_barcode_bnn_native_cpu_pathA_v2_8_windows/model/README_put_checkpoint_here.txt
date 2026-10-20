把当前 Path-A 训练得到的 checkpoint 放到这个文件夹，并命名为：

    best_bnn_qat.pth

默认导出脚本会读取：

    model\best_bnn_qat.pth

也可以在运行前设置环境变量 TB_PATHA_CKPT 指向其他位置。
