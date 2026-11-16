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

## 4. 提交作者 / 邮箱

提交作者**不是**由凭据里的 token 决定的，而是由 `user.name` / `user.email` 决定
（全局 → 仓库，仓库配置优先）。所以「推送账号」和「提交作者」可能不一致。

```powershell
# 只看当前仓库的提交身份
git config --local --get user.name
git config --local --get user.email

# 改成 GitHub 账号身份（推荐用 noreply 邮箱，避免暴露真实邮箱）
git config user.name  "frostnova-4ever"
git config user.email "156655287+frostnova-4ever@users.noreply.github.com"
```

noreply 邮箱格式：`<user id>+<login>@users.noreply.github.com`，
user id 可以从 `https://api.github.com/users/<login>` 的 `id` 字段拿到。

### 已经提交了，想改作者

```powershell
$env:FILTER_BRANCH_SQUELCH_WARNING = "1"
git filter-branch -f --env-filter "
export GIT_AUTHOR_NAME='frostnova-4ever'
export GIT_AUTHOR_EMAIL='156655287+frostnova-4ever@users.noreply.github.com'
export GIT_COMMITTER_NAME='frostnova-4ever'
export GIT_COMMITTER_EMAIL='156655287+frostnova-4ever@users.noreply.github.com'
" -- --all

# 懒一点只改最新一条也行：
# git commit --amend --reset-author --no-edit
```

改完必须强推（历史被重写了）：

```powershell
git push --force-with-lease=main:<改之前的 HEAD sha> origin main
```

`--force-with-lease` 比 `--force` 安全：只有在远端仍是你以为的那个 commit 时才覆盖。
新版 git 有时会报 `stale info`，把 sha 写进 `--force-with-lease=main:<sha>` 即可。

验证「只改了作者、内容没动」：树的哈希应该不变。

```powershell
git rev-parse "<旧commit>^{tree}"
git rev-parse "HEAD^{tree}"        # 两个值相同 = 文件内容零改动
```

`git filter-branch` 会留下 `refs/original/` 备份，确认没问题后删掉：

```powershell
git update-ref -d refs/original/refs/heads/main
```

## 5. 中文文件名

- 仓库里尽量用 UTF-8 文件名，`core.quotepath=false` 可以让 `git status` 直接显示中文：

```powershell
git config --global core.quotepath false
```

- PowerShell 控制台显示中文乱码通常是**终端编码**问题，不影响文件本身；
  用 `chcp 65001` 或 Windows Terminal 就能正常显示。

## 6. 常用检查

```powershell
git status -sb                 # 分支 + 改动概览
git log --oneline -5           # 最近提交
git log -1 --format="%an <%ae>"  # 作者
git remote -v                  # 远端地址
git ls-remote origin           # 远端分支（能连通说明代理/凭据都对了）
```

## 7. 大文件

- 视频成品别提交，`downloads/` 已在 `.gitignore` 里；
- 真要大文件用 Git LFS（本机已装）：

```powershell
git lfs install
git lfs track "*.mp4"
```

## 8. 常见报错

| 报错 | 原因 | 处理 |
|------|------|------|
| `Could not resolve host: github.com` | 网络/代理没通 | 加 `-c http.proxy=...` 或检查代理 |
| `Authentication failed` | 凭据失效 | 重新登录，或更新凭据管理器里的 token |
| `src refspec main does not match any` | 还没有提交 | 先 `git add` + `git commit` |
| `failed to push some refs` | 远端有新提交 | 先 `git pull --rebase` 再 push |
| `! [rejected] main -> main (stale info)` | force-with-lease 的期望值不对 | 用 `--force-with-lease=main:<远端当前 sha>` |
| 作者显示成别人 | `user.name/user.email` 是旧的 | 改配置 + `filter-branch`/`--amend` 重写 |

