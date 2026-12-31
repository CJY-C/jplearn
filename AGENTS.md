# 构建与发布约定

- 用户已要求后续交付的修复或优化都发布 GitHub Release。每轮工作完成后，更新应用版本、构建号和更新记录，完成本地检查，手动构建并发布新版本，无需再次询问。用户另有指示时按其要求执行。
- 同一轮的修改合并发布一次。中间提交、纯文档整理和未交付的课程草稿不触发构建。
- `.github/workflows/build.yml` 只保留 `workflow_dispatch`，不要添加 push、pull_request、tag 或定时触发。
- 发布时手动选择已检查的分支并设置 `publish_release=true`。用户只要求构建验收时设为 `false`。失败后先查看日志、修复并完成本地检查，不盲目重跑。
- 保留旧标签、Release 和 IPA。发布后核对版本、提交、课程和 IPA 校验值，确认下载可用，向用户提供 Release 和 IPA 直链。
