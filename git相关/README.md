# git相关

本仓库提交/推送时踩过的坑和常用命令。

## 1. 代理

国内直连 GitHub 经常超时，本机用的是本地代理 `127.0.0.1:7897`：

```powershell
# 只对这一次命令生效（推荐，不污染全局配置）
git -c http.proxy=http://127.0.0.1:7897 clone <url>
git -c http.proxy=http://127.0.0.1:7897 push origin main

# 或者写进仓库配置（只影响当前仓库）
git config http.proxy http://127.0.0.1:7897
git config --unset http.proxy      # 代理不用了就删掉

# 全局配置（影响所有仓库，慎用）
git config --global http.proxy http://127.0.0.1:7897
```

> 注意 `http.proxy` 只管 http(s)，SSH 走的是另一个配置；本仓库用 https。

## 2. 凭据

Windows 上 Git 用「凭据管理器」保存 GitHub 账号，`git credential fill` 能读出来：

```powershell
"protocol=https`nhost=github.com`n`n" | git credential fill
```

输出里 `username` / `password`（GitHub 的 password 就是 Personal Access Token）。
用 token 调 API 时不要再打印出来：

```powershell
$cred  = ("protocol=https`nhost=github.com`n`n" | git credential fill)
$token = ($cred | Select-String "password=").ToString().Split("=")[1]
$h = @{ Authorization = "Bearer $token"; "User-Agent" = "curl"; Accept = "application/vnd.github+json" }
Invoke-RestMethod "https://api.github.com/user" -Headers $h
```

## 3. 空仓库 / 首次推送

```powershell
git init
git add .
git commit -m "init"
git branch -M main
git remote add origin https://github.com/<owner>/<repo>.git
git -c http.proxy=http://127.0.0.1:7897 push -u origin main
```

克隆一个空仓库时 git 会提示 `You appear to have cloned an empty repository.`，正常。

## 4. 中文文件名

- 仓库里尽量用 UTF-8 文件名，`core.quotepath=false` 可以让 `git status` 直接显示中文：

```powershell
git config --global core.quotepath false
```

- PowerShell 控制台显示中文乱码通常是**终端编码**问题，不影响文件本身；
  用 `chcp 65001` 或 Windows Terminal 就能正常显示。

## 5. 常用检查

```powershell
git status -sb                 # 分支 + 改动概览
git log --oneline -5           # 最近提交
git remote -v                  # 远端地址
git ls-remote origin           # 远端分支（能连通说明代理/凭据都对了）
```

## 6. 大文件

- 视频成品别提交，`downloads/` 已在 `.gitignore` 里；
- 真要大文件用 Git LFS（本机已装）：

```powershell
git lfs install
git lfs track "*.mp4"
```

## 7. 常见报错

| 报错 | 原因 | 处理 |
|------|------|------|
| `Could not resolve host: github.com` | 网络/代理没通 | 加 `-c http.proxy=...` 或检查代理 |
| `Authentication failed` | 凭据失效 | 重新登录，或更新凭据管理器里的 token |
| `src refspec main does not match any` | 还没有提交 | 先 `git add` + `git commit` |
| `failed to push some refs` | 远端有新提交 | 先 `git pull --rebase` 再 push |
