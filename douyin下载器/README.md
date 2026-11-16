# 抖音下载器

批量下载抖音视频：**不需要登录、不需要 cookie、不需要签名**。

输入可以是分享文案、短链、完整链接或纯 19 位视频 ID。

## 文件

| 文件 | 作用 |
|---|---|
| `douyin_download.py` | 主脚本：解析目标 + 批量下载 |
| `verify_videos.py` | 用 ffprobe 校验文件是否可播 |
| `douyin.txt` | 目标清单（一行一个） |
| `run-download.bat` | 一键：下载 + 校验 |

## 用法

```powershell
# 按 douyin.txt 批量下载
python douyin_download.py --url-file douyin.txt --out-dir downloads --jobs 3

# 直接给链接 / 分享文案 / ID
python douyin_download.py --targets "https://v.douyin.com/xxxxxxx/" "7704349596708785444"

# 只看解析结果（ID、标题、最佳画质），不下载
python douyin_download.py --resolve-only --url-file douyin.txt

# 校验
python verify_videos.py --dir downloads
```

`--proxy http://127.0.0.1:7897` 可选；国内直连不需要，海外或走本地代理时再加。

## 支持的输入

| 写法 | 例子 |
|---|---|
| 完整链接 | `https://www.douyin.com/video/7704349596708785444` |
| 短链 | `https://v.douyin.com/iRxxxxx/`（会自动跟随 302） |
| 分享文案 | `7.87 复制打开抖音... https://v.douyin.com/xxxx/`（自动抠链接） |
| 纯视频 ID | `7704349596708785444` |

同一个视频的不同写法会去重，只下一次。

## 实测输出

```
$ python douyin_download.py --url-file douyin.txt --out-dir downloads --jobs 3
out dir: ...\douyin下载器\downloads
entries: 3
videos : 3

[OK]   720x1280 h264 22.33s  1.4 MiB  [normal_720_0]  ...卫生间... [7704349596708785444].mp4
[OK]   1280x720 h264 15.95s  5.6 MiB  [play-720p]     ...极致的手法... [7704349626178281384].mp4
[OK]   1280x720 h264 96.15s 34.2 MiB  [play-720p]     ...英孚全国年会... [7704349630251182591].mp4

3/3 downloaded.

$ python verify_videos.py --dir downloads
ALL PASS: 3 file(s) are playable h264 mp4.
```

## 画质：只有 720p

**这是抖音的游客限制，不是脚本的 bug。** 实测证据：

| 请求 | 拿到的分辨率 |
|---|---|
| `aweme/v1/play/?ratio=1080p` | 576x1024（反而更低） |
| `aweme/v1/play/?ratio=720p` | 720x1280 |
| `aweme/v1/play/?ratio=origin` | 720x1280 |
| 视频元数据 `video.width/height` | 1080x1920（原始素材，但不外发） |
| `video.bit_rate` 里最高的 gear | 720x1280 |

也就是说元数据写着 1080x1920，但游客能拿到的流最高 720p。
要 1080p 必须登录（`sessionid` 等 cookie），本脚本**默认不读任何 cookie**。

## 实现原理

```
输入(分享文案/链接/ID)
  → v.douyin.com 302 跟随，正则抠出 19 位 aweme_id
  → 移动端 feed API:  api5-normal-c-hl.amemv.com/aweme/v1/feed/?aweme_id=..&aid=1128
       （免 cookie、免 a_bogus 签名；备用节点 aweme.snssdk.com）
  → 从 video.bit_rate / video.play_addr 里挑最高 H.264 流
  → aweme/v1/play/?video_id=<uri>&ratio=720p  （无水印版本）
  → 保存 MP4 → ffprobe 校验
```

为什么不用 `www.douyin.com/aweme/v1/web/aweme/detail/`：

```
$ curl '.../web/aweme/detail/?aweme_id=...&aid=6383'
403  Blocked by ArgusSecurityPlugin Uifid Not Found
403  Blocked by ArgusSecurityPlugin Signature Not Found   # 补了 UIFID 之后
```

PC 端详情接口要 `a_bogus` 签名（站点 VM 生成），移动端 feed 通道完全绕开它。

## 关于水印

元数据里 `has_watermark: true`，但 `aweme/v1/play/` 端点返回的是**干净版本**：
`play` 时长 22.33s / 1.4 MiB，`playwm` 是 25.33s / 2.5 MiB（多出 3 秒片尾水印动画）。
脚本用的是 `play`。

## 已知限制

- 游客最高 **720p**（见上）；1080p 需登录。
- **图集/图文**作品没有视频流，会明确报 `image post (图集), not a video`。
- 关键词不能精确搜索（抖音搜索接口要签名），传关键词只会退化成「最新视频列表」的第一个，
  所以推荐直接给链接或 ID。
- CDN 链接有时效（几小时），脚本每次现取现下，不缓存直链。
- 抖音接口随时可能变；变了就改 `FEED_HOSTS` / `candidate_streams` 这两处。

## 依赖

- Python 3.10+，`pip install requests`
- `ffprobe`（校验用；不在 PATH 就设环境变量 `FFPROBE`）
