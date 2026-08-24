"""HITL (Human-in-the-Loop) 模块。

为知行企业提供三层 HITL 保护：
- Layer 1: 自动防御（权限检查 + Deny-First）
- Layer 2: 同步确认（对话内审批）
- Layer 3: 异步审批（WeCom 审批卡片）

详见 docs/superpowers/specs/hitl-design.md
"""
