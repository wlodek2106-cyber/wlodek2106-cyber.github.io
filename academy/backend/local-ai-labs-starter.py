#!/usr/bin/env python3
"""Zer0Life Local AI Labs — local examples only, standard library.
Read the lesson before running. No model downloads, paid APIs, authentication,
remote hosts, or hidden background work. The workflow command is offline.
"""
import argparse
import http.client
import json
import sys
import unittest
from unittest.mock import patch

CHECKPOINT = "sd_xl_base_1.0.safetensors"
MODEL = "qwen2.5:1.5b"
IMAGE_PROMPT = "minimal product photo of a ceramic coffee cup, cream studio background, soft window light, centered subject"
TEXT_PROMPT = "Составь короткий бриф: кофейня, вертикальное видео 30 секунд. Не добавляй вымышленные факты."
MAX_RESPONSE = 2 * 1024 * 1024


def make_graph(seed=41, size=768):
    # Standard ComfyUI /prompt API format, not a workflow UI export.
    return {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": CHECKPOINT}},
        "2": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["1", 1], "text": IMAGE_PROMPT}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["1", 1], "text": "blurry, distorted, watermark, text"}},
        "4": {"class_type": "EmptyLatentImage", "inputs": {"width": size, "height": size, "batch_size": 1}},
        "5": {"class_type": "KSampler", "inputs": {"model": ["1", 0], "positive": ["2", 0],
              "negative": ["3", 0], "latent_image": ["4", 0], "seed": seed, "steps": 24,
              "cfg": 6.5, "sampler_name": "euler", "scheduler": "normal", "denoise": 1.0}},
        "6": {"class_type": "VAEDecode", "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
        "7": {"class_type": "SaveImage", "inputs": {"images": ["6", 0], "filename_prefix": "Academy_Coffee"}},
    }


def local_post(port, path, body):
    # Explicit loopback; http.client doesn't use proxy env vars or follow redirects.
    if (port, path) not in ((8188, "/prompt"), (11434, "/api/chat")):
        raise ValueError("Unsupported local endpoint")
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=300)
    try:
        conn.request("POST", path, json.dumps(body, ensure_ascii=False).encode("utf-8"),
                     headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        if resp.status != 200:
            raise RuntimeError(f"Local server returned HTTP {resp.status}. Check the terminal and installation.")
        raw = resp.read(MAX_RESPONSE + 1)
        if len(raw) > MAX_RESPONSE:
            raise RuntimeError("Local response exceeded size limit")
        return json.loads(raw)
    finally:
        conn.close()


def queue_image(seed, size):
    result = local_post(8188, "/prompt", {"prompt": make_graph(seed, size)})
    if not result.get("prompt_id"):
        raise RuntimeError("No prompt_id; request not confirmed")
    return result["prompt_id"]


def ask_ollama(prompt):
    body = {"model": MODEL, "messages": [
        {"role": "system", "content": "Ты редактор учебного брифа. Не добавляй неизвестные факты."},
        {"role": "user", "content": prompt}], "stream": False,
        "options": {"num_predict": 350, "temperature": 0.3}}
    result = local_post(11434, "/api/chat", body)
    answer = result.get("message", {}).get("content")
    if not isinstance(answer, str) or not answer.strip():
        raise RuntimeError("No text from local Ollama")
    return answer


class OfflineTests(unittest.TestCase):
    def test_graph(self):
        a, b = make_graph(), make_graph(42, 512)
        self.assertEqual(len(a), 7)
        self.assertEqual(a["1"]["inputs"]["ckpt_name"], CHECKPOINT)
        self.assertEqual(b["4"]["inputs"]["batch_size"], 1)
        self.assertEqual(b["4"]["inputs"]["width"], 512)
        self.assertEqual(b["5"]["inputs"]["seed"], 42)
        for node in b.values():
            for value in node["inputs"].values():
                if isinstance(value, list):
                    self.assertIn(value[0], b)
        self.assertEqual(a["7"]["inputs"]["images"], ["6", 0])
        self.assertEqual(json.loads(json.dumps(a)), a)

    @patch(__name__ + ".local_post", return_value={"prompt_id": "test-not-real"})
    def test_queue_payload(self, post):
        self.assertEqual(queue_image(41, 768), "test-not-real")
        post.assert_called_once_with(8188, "/prompt", {"prompt": make_graph(41, 768)})

    @patch(__name__ + ".local_post", return_value={"message": {"content": "sample"}})
    def test_chat_payload(self, post):
        self.assertEqual(ask_ollama("demo"), "sample")
        port, route, payload = post.call_args.args
        self.assertEqual((port, route), (11434, "/api/chat"))
        self.assertEqual(payload["model"], MODEL)
        self.assertFalse(payload["stream"])
        self.assertEqual(payload["messages"][-1]["content"], "demo")

    @patch("http.client.HTTPConnection")
    def test_transport(self, connection):
        conn = connection.return_value
        response = conn.getresponse.return_value
        response.status = 200
        response.read.return_value = b'{"ok": true}'
        self.assertEqual(local_post(8188, "/prompt", {"prompt": {}}), {"ok": True})
        connection.assert_called_once_with("127.0.0.1", 8188, timeout=300)
        conn.close.assert_called_once()
        with self.assertRaises(ValueError):
            local_post(443, "/prompt", {})

    @patch("http.client.HTTPConnection")
    def test_no_redirect_follow(self, connection):
        response = connection.return_value.getresponse.return_value
        response.status = 302
        with self.assertRaises(RuntimeError):
            local_post(8188, "/prompt", {})
        connection.assert_called_once()
        connection.return_value.request.assert_called_once()


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("workflow", "comfy"):
        p = commands.add_parser(name)
        p.add_argument("--seed", type=int, default=41)
        p.add_argument("--size", type=int, default=768, choices=(512, 768, 1024))
    p = commands.add_parser("ollama")
    p.add_argument("--prompt", default=TEXT_PROMPT)
    commands.add_parser("self-test")
    args = parser.parse_args()
    if args.command in ("workflow", "comfy") and not 0 <= args.seed < 2**32:
        parser.error("seed must be 0..4294967295")
    if args.command == "ollama" and not 1 <= len(args.prompt.strip()) <= 4000:
        parser.error("prompt must be 1..4000 characters")
    return args


def main():
    args = parse_args()
    if args.command == "workflow":
        print(json.dumps(make_graph(args.seed, args.size), indent=2))
    elif args.command == "self-test":
        result = unittest.TextTestRunner(verbosity=2).run(
            unittest.defaultTestLoader.loadTestsFromTestCase(OfflineTests))
        return 0 if result.wasSuccessful() else 1
    else:
        try:
            if args.command == "comfy":
                print("Queued local ComfyUI prompt:", queue_image(args.seed, args.size))
                print("Check the ComfyUI queue and local output directory; submission isn't proof of completion.")
            else:
                print(ask_ollama(args.prompt))
        except (OSError, RuntimeError, ValueError, TypeError, AttributeError) as err:
            print("Local exercise failed:", err, file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
