# 阈值判断与二值打包

部分INT8层或BNN层不需要输出完整8位数，只需比较累加值与阈值，把结果写入64位特征字中的指定bit。

- `direction_le=0`：使用`accumulator>=threshold`；
- `direction_le=1`：使用`accumulator<=threshold`；
- `bit_index`：本次结果写入64位字的哪一位；
- `word_in/word_out`：保留其他63位，只更新目标位。

```bat
xvlog --sv threshold_bit_packer.sv tb_threshold_bit_packer.sv
xelab tb_threshold_bit_packer -s packer_sim
xsim packer_sim -runall
```
