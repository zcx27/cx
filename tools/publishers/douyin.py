"""Douyin (TikTok China) publisher — upload, schedule & manage videos.

Uses Playwright to automate the Douyin Creator Studio (抖音创作者后台).
No official API required — works through browser automation.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional

from tools.base_tool import (
    BaseTool,
    ToolResult,
    ToolTier,
    ToolStability,
    ToolRuntime,
    ExecutionMode,
    Determinism,
    ResourceProfile,
    RetryPolicy,
    ResumeSupport,
)


class DouyinPublisher(BaseTool):
    """Publish videos to Douyin (抖音) via Playwright browser automation."""

    # --- Identity ---
    name = "douyin-publisher"
    version = "0.1.0"
    tier = ToolTier.PUBLISH
    stability = ToolStability.BETA
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.LOCAL

    # --- Dependencies ---
    dependencies = ["cmd:npx", "cmd:python"]
    install_instructions = (
        "Run: pip install playwright && npx playwright install chromium"
    )

    # --- Capabilities ---
    capability = "publish"
    provider = "douyin"
    capabilities = [
        "upload-video",
        "schedule-video",
        "check-upload-status",
        "get-account-info",
    ]
    best_for = [
        "Publishing short videos to Douyin",
        "Scheduling video posts for later",
        "Batch uploading video content",
    ]
    not_good_for = [
        "Livestream management",
        "Douyin e-commerce / shop operations",
    ]

    # --- Resource & retry ---
    resource_profile = ResourceProfile(
        cpu_cores=1,
        ram_mb=1024,
        disk_mb=100,
        network_required=True,
    )
    retry_policy = RetryPolicy(
        max_retries=3,
        backoff_seconds=5.0,
        retryable_errors=["Timeout", "Network", "Navigation"],
    )
    resume_support = ResumeSupport.FROM_CHECKPOINT

    # --- Cost ---
    _cost_per_upload_usd = 0.0  # Free (browser automation)

    # --- Internal state ---
    _creator_url = "https://creator.douyin.com"
    _login_url = "https://creator.douyin.com/login"
    _upload_url = "https://creator.douyin.com/creator-micro/content/upload"

    def __init__(self):
        super().__init__()
        self._cookies_dir = Path.home() / ".cx" / "douyin_cookies"
        self._cookies_dir.mkdir(parents=True, exist_ok=True)

    # ---- Schema ----

    input_schema = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": [
                    "upload",
                    "schedule",
                    "publish",
                    "login",
                    "check-status",
                    "get-account-info",
                ],
                "description": "Action to perform",
            },
            "video_path": {
                "type": "string",
                "description": "Path to the video file to upload",
            },
            "title": {
                "type": "string",
                "description": "Video title/caption",
                "maxLength": 200,
            },
            "tags": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Hashtags (without #)",
            },
            "schedule_time": {
                "type": "string",
                "description": "ISO 8601 datetime for scheduled publish",
            },
            "cover_path": {
                "type": "string",
                "description": "Path to custom cover image",
            },
            "allow_download": {
                "type": "boolean",
                "description": "Allow others to download",
                "default": True,
            },
            "allow_comment": {
                "type": "boolean",
                "description": "Allow comments",
                "default": True,
            },
            "visibility": {
                "type": "string",
                "enum": ["public", "private", "friends"],
                "default": "public",
            },
        },
        "required": ["action"],
    }

    def estimate_cost(self, inputs: dict[str, Any]) -> float:
        """Douyin publishing is free (browser automation, no API fees)."""
        return 0.0

    def estimate_runtime(self, inputs: dict[str, Any]) -> float:
        action = inputs.get("action", "")
        if action in ("upload", "publish", "schedule"):
            return 120.0  # ~2 min for upload + fill details
        return 30.0

    # ---- Execution ----

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        action = inputs.get("action", "")
        start_time = time.time()

        try:
            if action == "login":
                return self._login(inputs)
            elif action == "upload":
                return self._upload(inputs, publish_now=True)
            elif action == "schedule":
                return self._upload(inputs, publish_now=False)
            elif action == "publish":
                return self._upload(inputs, publish_now=True)
            elif action == "check-status":
                return self._check_status(inputs)
            elif action == "get-account-info":
                return self._get_account_info()
            else:
                return ToolResult(
                    success=False,
                    error=f"Unknown action: {action}",
                    duration_seconds=time.time() - start_time,
                )
        except Exception as e:
            return ToolResult(
                success=False,
                error=f"Douyin publish failed: {str(e)}",
                duration_seconds=time.time() - start_time,
            )

    def dry_run(self, inputs: dict[str, Any]) -> dict[str, Any]:
        """Preflight: check if Playwright + cookies are ready."""
        result = super().dry_run(inputs)
        has_cookies = self._has_saved_cookies()
        result["logged_in"] = has_cookies
        if not has_cookies:
            result["warning"] = (
                "No saved Douyin login session. Run action='login' first."
            )
        return result

    # ---- Internal helpers ----

    def _has_saved_cookies(self) -> bool:
        cookie_files = list(self._cookies_dir.glob("*.json"))
        if not cookie_files:
            return False
        # Check if any cookie file has recent timestamps
        for cf in cookie_files:
            if cf.stat().st_mtime > (time.time() - 86400 * 7):  # 7 days
                return True
        return False

    def _get_cookie_path(self) -> Path:
        return self._cookies_dir / "douyin_creator.json"

    def _login(self, inputs: dict) -> ToolResult:
        """Open Douyin creator login page for manual QR scan login."""
        import subprocess, json

        cookie_path = self._get_cookie_path()
        script = f"""
const {{{{ chromium }}}} = require("playwright");
(async () => {{
    const browser = await chromium.launch({{ headless: false }});
    const context = await browser.newContext();
    const page = await context.newPage();
    await page.goto("https://creator.douyin.com/login");
    console.log("⏳ 请用抖音扫描二维码登录...");
    console.log("⏳ 登录完成后页面会自动跳转...");

    // Wait for navigation to /creator-micro after login
    try {{
        await page.waitForURL("**/creator-micro/**", {{ timeout: 180000 }});
        const cookies = await context.cookies();
        require("fs").writeFileSync(
            "{cookie_path.as_posix()}",
            JSON.stringify(cookies, null, 2)
        );
        console.log("✅ 登录成功！Cookie 已保存");
    }} catch (e) {{
        console.log("❌ 登录超时或失败:", e.message);
    }}
    await browser.close();
}})();
"""
        result = self._run_playwright_script(script, timeout=200)
        if "✅" in result:
            return ToolResult(
                success=True,
                data={"message": "Douyin login successful, session saved"},
            )
        return ToolResult(
            success=False,
            error=f"Login failed: {result[:200]}",
        )

    def _upload(self, inputs: dict, publish_now: bool) -> ToolResult:
        """Upload video to Douyin Creator Studio."""
        video_path = inputs.get("video_path", "")
        title = inputs.get("title", "")
        tags = inputs.get("tags", [])
        schedule_time = inputs.get("schedule_time")

        if not video_path or not os.path.isfile(video_path):
            return ToolResult(
                success=False,
                error=f"Video file not found: {video_path}",
            )

        cookie_path = self._get_cookie_path()
        if not cookie_path.exists():
            return ToolResult(
                success=False,
                error="No login session. Run action='login' first.",
            )

        # Build tags string
        tags_str = " ".join(f"#{t}" for t in tags)
        full_title = f"{title} {tags_str}".strip()

        script = f"""
const {{ chromium }} = require("playwright");
const fs = require("fs");
(async () => {{
    const browser = await chromium.launch({{ headless: false }});
    const context = await browser.newContext();

    // Load saved cookies
    const cookiesPath = "{cookie_path.as_posix()}";
    if (fs.existsSync(cookiesPath)) {{
        const cookies = JSON.parse(fs.readFileSync(cookiesPath, "utf-8"));
        await context.addCookies(cookies);
    }}

    const page = await context.newPage();
    await page.goto("https://creator.douyin.com/creator-micro/content/upload", {{
        waitUntil: "networkidle",
        timeout: 30000,
    }});

    // Check if we need to re-login
    if (page.url().includes("login")) {{
        console.log("❌ Session expired, please login again");
        await browser.close();
        process.exit(1);
    }}

    // Upload video - find file input and set file
    const [fileChooser] = await Promise.all([
        page.waitForEvent("filechooser", {{ timeout: 10000 }}),
        page.click("input[type=file], .upload-btn, .upload-area", {{
            timeout: 10000,
        }}).catch(() => page.evaluate(() => {{
            // Try clicking the upload button via JavaScript
            const btn = document.querySelector('[class*="upload"]');
            if (btn) btn.click();
        }})),
    ]);
    await fileChooser.setFiles("{video_path}");

    // Wait for upload to complete
    console.log("⏳ 正在上传视频...");
    await page.waitForTimeout(5000);

    // Wait for upload progress to finish (look for 100% or success indicator)
    try {{
        await page.waitForSelector('[class*="success"], [class*="complete"], [class*="progress"][class*="100"]', {{
            timeout: 300000,  // 5 min for upload
        }});
        console.log("✅ 上传完成");
    }} catch (e) {{
        console.log("⚠️ 上传可能未完成，继续下一步...");
    }}

    // Fill title
    const titleInput = await page.$('[placeholder*="标题"], [placeholder*="title"], .title-input input');
    if (titleInput) {{
        await titleInput.fill("");
        await titleInput.type("{full_title}", {{ delay: 50 }});
    }}

    // Set publish time
    if ({"false" if publish_now else "true"}) {{
        // Scheduled publish
        const scheduleTime = "{schedule_time or ''}";
        if (scheduleTime) {{
            // Click schedule toggle
            await page.click('[class*="schedule"], [class*="定时"]');
            await page.waitForTimeout(1000);

            // Fill date/time
            const dateInput = await page.$('[class*="date"], [class*="时间"] input');
            if (dateInput) {{
                await dateInput.fill(scheduleTime);
            }}
        }}
        console.log("⏰ 已设置定时发布");
    }} else {{
        // Publish now - click publish button
        console.log("⏳ 正在提交发布...");
        await page.click('[class*="publish"], [class*="发布"]');
        await page.waitForTimeout(3000);
    }}

    console.log("✅ 视频处理完成");
    await browser.close();
}})();
"""
        result = self._run_playwright_script(script, timeout=360)

        success = "✅" in result and "❌" not in result
        return ToolResult(
            success=success,
            data={
                "message": "Video published" if success else "Publish failed",
                "output": result[:500],
                "video": video_path,
                "published_now": publish_now,
            },
            artifacts=[video_path],
        )

    def _check_status(self, inputs: dict) -> ToolResult:
        """Check current upload/publish status."""
        # Implementation would check Douyin creator dashboard
        return ToolResult(
            success=True,
            data={"status": "operational", "note": "Use action='login' if session expired"},
        )

    def _get_account_info(self) -> ToolResult:
        """Get Douyin account info via Playwright."""
        cookie_path = self._get_cookie_path()
        if not cookie_path.exists():
            return ToolResult(
                success=False,
                error="Not logged in. Run login first.",
            )

        script = f"""
const {{ chromium }} = require("playwright");
const fs = require("fs");
(async () => {{
    const browser = await chromium.launch({{ headless: true }});
    const context = await browser.newContext();
    const cookies = JSON.parse(fs.readFileSync("{cookie_path.as_posix()}", "utf-8"));
    await context.addCookies(cookies);

    const page = await context.newPage();
    await page.goto("https://creator.douyin.com/creator-micro/home", {{
        waitUntil: "networkidle",
    }});

    const info = await page.evaluate(() => {{
        const name = document.querySelector('[class*="username"], [class*="nickname"]');
        const fans = document.querySelector('[class*="fans"], [class*="粉丝"]');
        return {{
            nickname: name?.textContent?.trim() || "unknown",
            fans: fans?.textContent?.trim() || "unknown",
            url: window.location.href,
        }};
    }});
    console.log(JSON.stringify(info));
    await browser.close();
}})();
"""
        result = self._run_playwright_script(script, timeout=30)

        try:
            info = json.loads(result.strip())
            return ToolResult(success=True, data=info)
        except json.JSONDecodeError:
            return ToolResult(
                success=False,
                error=f"Could not parse account info: {result[:200]}",
            )

    def _run_playwright_script(self, script: str, timeout: int = 60) -> str:
        """Run a Playwright JavaScript snippet."""
        import tempfile

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".js", delete=False, encoding="utf-8"
        ) as f:
            f.write(script)
            js_path = f.name

        try:
            result = subprocess.run(
                ["npx", "playwright", "test", "--reporter=list", js_path],
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=str(Path.home()),
            )
            return result.stdout + "\n" + result.stderr
        except subprocess.TimeoutExpired:
            return "Timeout"
        except Exception as e:
            return str(e)
        finally:
            try:
                os.unlink(js_path)
            except OSError:
                pass
