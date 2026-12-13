# Browser Engine for Playbook

独立的打包仓库，不是 OpenCode Rune 的 fork。这里维护上游源码提交、原厂签名成品的哈希、云端编译脚本和装包自检。不复制上游源码，也不重新分发 CEF/Chromium。与 Anomaly/OpenCode 无官方关系。

## 给 Playbook 本机装引擎

支持目标：Apple Silicon macOS 和 Windows x64。需要 Python 3.10+。从本仓库 Release 下载并解压 install kit，然后运行：

- macOS: `python3 scripts/engine.py ~/playbook-browser-engine`
- Windows PowerShell: `python scripts/engine.py "$HOME\playbook-browser-engine"`

指定一个新目录。脚本下载原厂签名整包，校验固定大小、SHA-256、架构和签名后才放进目标目录，并打印引擎的绝对路径。临时下载会删除，不需要 Rust、源码、OpenCode Rune 本体或编译缓存；Chromium 运行时本身仍占磁盘。这里不修改 Playbook。该引擎是 sidecar，不是独立浏览器；宿主需要实现相应 revision 的 IPC 和帧传输协议，建议使用独立 profile。

`engine.lock.json` 固定原厂清单 sequence 36 的组合包及其哈希，并单独固定供构建用的源代码提交。源码 pin 的 CEF 和协议 revision 与原厂包一致；不宣称原厂包由这个精确 commit 构建。

## 构建与发布

- `Build unsigned source wrappers`：打包输入变更自动触发，也可手动启动；原生 runner 浅拉固定提交的完整源码树，复用上游脚本产出未签名 wrapper 开发包。不要把开发包作为供用户打开网页的生产版本。自编译成品需要自己的签名和发布验证；不关闭沙箱或系统安全检查。
- `Verify and publish Playbook engine kit`：两个原生 runner 验证签名包，并通过本地 IPC 加载合成网页。Windows 另运行固定版本的上游沙箱自检。检查通过后，main 按 `VERSION` 为新版本发布安装工具包和 SHA256SUMS。大体积运行时仍从上游下载。
- [官方清单](https://anoma.ly/release/opencode-rune/browser-engine/stable.json) · [上游发布说明](https://github.com/anomalyco/opencode-rune/blob/dev/docs/releasing.md)。引擎及第三方依赖保留原许可；本仓库许可仅适用于本仓库脚本。
