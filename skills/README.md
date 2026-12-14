# skills：合格的 AI Skill 应该长什么样

[← 返回仓库首页](../README.md)

## 1. Skill 是什么

Skill 是给 AI 的一份“操作说明书”：什么时候用、输入是什么、什么情况下必须拒绝。

## 2. 常见误区

很多 Skill 只有一段提示词，没有任何办法验证 AI 是否真的按说明做了。**只有说明没有检查，等于没有约束。**

## 3. 本仓库的写法：说明书 + 自检脚本

```text
skills/async-iaas-gate/
├── SKILL.md    # 说明书：适用场景、输入格式、拒绝条件
└── verify.sh   # 自检脚本：用正反例真正跑一遍，确认规则生效
```

运行自检：

```bash
bash skills/async-iaas-gate/verify.sh
# 输出：async-iaas-gate contract verified
```

自检内容：通过样例必须返回退出码 0；“202 但卡住”和“评审过期”两个反例必须返回退出码 2。任何一条不符合，脚本就失败，CI 也会失败。

| 文件 | 作用 |
| --- | --- |
| [`async-iaas-gate/SKILL.md`](async-iaas-gate/SKILL.md) | Skill 说明书 |
| [`async-iaas-gate/verify.sh`](async-iaas-gate/verify.sh) | 契约自检脚本 |
