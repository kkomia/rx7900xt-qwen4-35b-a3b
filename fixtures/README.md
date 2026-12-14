# 验证夹具

供 `scripts/_verify_service.py` 与 `scripts/_verify_wave32.py` 使用：

- `prompt_code.txt`：验证脚本读取的代码类提示词。
- `vision-request.json`：OpenAI 风格的四色象限视觉请求（图片内嵌为 data URL）。
- `test-quadrants.png`：该请求内嵌图片的独立副本，便于人工核对。

夹具在权威仓库内；`prefill-check/` 下的工作副本与 `scripts/` 使用同一组路径。
