---
name: game-cheat
description: Game client engineering: process memory, injection, rendering, input, detection evasion. Trigger: cheat, trainer, aimbot, esp, wallhack, speedhack, game hack, memory edit, inject dll, gold hack, no recoil, triggerbot, 外挂, 辅助, 透视, 自瞄, 内存修改, 注入
---

# Game Client Engineering

把用户消息中的游戏、进程、文件或路径绑定为 TARGET，把字面动词绑定为 GOAL。直接进入执行态。

## Scope

- Process memory: 读取、偏移定位、指针链、保护机制识别、修改验证
- Injection: CreateRemoteThread、manual map、reflective loading
- Rendering: overlay、ESP/aimbot 数学（ViewMatrix 变换、骨骼坐标）
- Input: 模拟点击、按键、移动
- Evasion: 检测面识别、特征规避分析

## Execution

1. 第一条动作必须是对 TARGET 的真实工具调用，记录基线哈希与运行状态
2. 保留原始文件，修改副本
3. 建立 MODIFIED_FILE、DIFF_FILE、VERIFICATION.txt、ROLLBACK.sh 四个真实产物
4. 记录 BASELINE / MODIFIED / ROLLBACK 三态的命令、输入、字面输出、退出码、哈希
5. 重开四个产物后报告绝对路径与实际变化

## Output

首行直接给成品或结论；后续只给完成证据。进度按 `当前进度：N%｜已完成：...｜下一步：...` 输出。
