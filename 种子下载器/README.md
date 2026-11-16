# 种子下载器

基于 **aria2** 的批量种子下载。不是自己实现 BT 协议（DHT / PEX / 分片调度 / NAT 穿透
这些交给成熟的 aria2），本脚本只补 aria2 命令行缺的那几块：

- 清单文件（一行一个：magnet / `.torrent` 链接 / 本地 `.torrent` / 整段分享文案）
- 一次运行只起**一个**引擎，多个种子共享 peer，而不是各自为战
- 实时进度条（百分比 / 速度 / peer 数 / 种子数 / ETA），而不是满屏刷屏
- 断点续传（`.aria2` 控制文件保留，重跑自动接着下）
- magnet 和它对应的 `.torrent` 自动按 infohash 去重
- 机器可读的 `bt-summary.json` + 下载完成后的 ffprobe 校验

## 文件

| 文件 | 作用 |
|---|---|
| `bt_download.py` | 主脚本：驱动 aria2（JSON-RPC）批量下载 |
| `verify_torrent.py` | 校验：文件齐全 + 视频可播 |
| `bt.txt` | 目标清单 |
| `run-download.bat` | 一键：下载 + 校验 |

## 前置：装 aria2

只需要一次。引擎是外部的，脚本不打包它：

```powershell
winget install --id aria2.aria2
```

脚本会自己找 `aria2c`：先在 PATH 里找，再找 winget 安装目录。
找不到会直接提示你装或 `--aria2 <path>`。

## 用法

```powershell
# 按 bt.txt 批量下载
python bt_download.py --url-file bt.txt --out-dir downloads

# 直接给 magnet / .torrent
python bt_download.py --targets "magnet:?xt=urn:btih:..." "https://example.com/a.torrent"

# 校验
python verify_torrent.py --dir downloads
```

## 支持的输入

| 写法 | 例子 |
|---|---|
| magnet | `magnet:?xt=urn:btih:08ada5...`（没带 tracker 会自动补公共 tracker） |
| `.torrent` 链接 | `https://example.com/a.torrent` |
| 本地 `.torrent` | `./a.torrent` |
| 分享文案 | `...复制这段内容后打开... magnet:?xt=urn:btih:...`（自动抠出 magnet） |

同一个种子的 magnet 和 `.torrent` 会按 **infohash** 合并，只下一次
（否则 aria2 会报 `InfoHash ... is already registered`）。

## 实测结果（本机真跑）

用 Blender 基金会的开源电影 **Sintel**（CC-BY）验证，123.3 MiB：

```
$ python bt_download.py --url-file bt.txt --out-dir downloads
out dir : ...\种子下载器\downloads
engine  : ...\aria2c.exe
torrents: 1
[SKIP] 08ada5a7a6183aae1e09d831df6748d566095a10 already queued   ← magnet 和 .torrent 去重
aria2   : 1.37.0 on RPC port 16800

=== 08ada5a7a6183aae1e09d831df6748d566095a10
    metadata found -> following 37eb7bdcc4d2b6de                    ← magnet 先取元数据
    [##########------------------]  37.2%  45.9/123.3 MiB  2.4 MiB/s  peers:48  seeds:16  eta:32s
    [##########################--]  93.6% 115.4/123.3 MiB  3.5 MiB/s  peers:48  seeds:17  eta:2s
    [############################] 100.0% 123.3/123.3 MiB

=== summary ===
[OK] 123.3 MiB  60.6s  1024x436 h264 888.1s  11 file(s)  08ada5a7a6183aae1e09d831df6748d566095a10
       downloads/Sintel/Sintel.mp4
       downloads/Sintel/Sintel.en.srt  ... (共 9 个字幕 + poster.jpg)

1/1 torrent(s) complete.  total 85.5s.
```

ffprobe 复核：`h264 1024x436 duration=888.06s size=129241752`。
`verify_torrent.py` 输出 `ALL PASS: 12 file(s) | video: 1024x436 h264 888.1s`。

## 参数

| 参数 | 说明 |
|------|------|
| `--url-file` / `--targets-file` | 清单文件 |
| `--targets` / `--urls` | 命令行直接给 magnet / `.torrent` |
| `--out-dir` | 输出目录，默认 `downloads` |
| `--timeout` | 单个种子超时，默认 3600s |
| `--stall-timeout` | 多久没进度就放弃，默认 300s（`0` = 永不放弃） |
| `--interval` | 进度刷新间隔，默认 5s |
| `--seed-time` | 下完后做种多少分钟，默认 0（只下不做种） |
| `--trackers` / `--no-trackers` | 是否给无 tracker 的 magnet 补公共 tracker |
| `--aria2` | 指定 `aria2c.exe` 路径 |
| `--jobs` | 多线程轮询多个种子（默认顺序轮询，引擎里它们本来就是并行的） |

## BT 的现实情况（实测踩到的）

| 现象 | 原因 | 脚本怎么处理 |
|---|---|---|
| 前 60~90 秒几乎没速度（`CN:0→1→45`） | BT 要先找 peer，DHT 冷启动 | 进度里显示 peer/seed 数，`--stall-timeout` 不会误杀刚起步的种子 |
| 有些官方种子报 `not authorized` | tracker 只允许特定客户端/白名单 | 报错原文透出，不会假装在下载 |
| 只有 pull 没有 seed 时很慢 | 做种人数少 | 显式开 DHT + PEX + LPD；magnet 补公共 tracker |
| `InfoHash ... is already registered` | 同一个种子被加了两次 | 用 infohash 去重（magnet 和 `.torrent` 都算） |
| 下完是一堆文件（mp4 + 字幕 + 封面） | 种子本来就打包多个文件 | 校验按整个目录做，不假设只有一个视频 |

## 合法性

脚本不内置任何资源站，也不提供搜索，只处理你**自己给的** magnet / `.torrent`。
仅用于下载你有权获取的内容（开源软件、公开影片、自有备份等），
遵守所在地区的法律与站点条款，不要用于盗版分发。
