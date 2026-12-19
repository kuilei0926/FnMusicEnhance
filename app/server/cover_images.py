#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""飞牛音乐官方封面文件布局兼容。"""

import os
import shutil
import subprocess
import tempfile


_VARIANT_SIZES = {
    "album": (160, 600),
    "artist": (160,),
}


def _resize_jpeg(image_bytes, size):
    """使用系统 ffmpeg 生成正方形 JPEG 缩略图。"""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("生成封面缩略图需要安装 ffmpeg")
    command = [
        ffmpeg, "-v", "error", "-i", "pipe:0", "-frames:v", "1",
        "-vf", "scale={0}:{0}:force_original_aspect_ratio=increase,crop={0}:{0}".format(size),
        "-q:v", "2", "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1",
    ]
    result = subprocess.run(
        command, input=image_bytes, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, check=False,
    )
    if result.returncode != 0 or not result.stdout.startswith(b"\xff\xd8"):
        detail = result.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError("ffmpeg 生成 %s 封面缩略图失败%s" % (size, ": " + detail if detail else ""))
    return result.stdout


def _atomic_write(path, content):
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    fd, temp_path = tempfile.mkstemp(prefix=".cover-", dir=directory)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
        os.chmod(temp_path, 0o644)
        os.replace(temp_path, path)
    except Exception:
        try:
            os.unlink(temp_path)
        except OSError:
            pass
        raise


def write_cover_files(cover_root, entity_type, cover_guid, image_bytes):
    """写入原图及官方客户端使用的缩略图，全部成功后返回 None。"""
    directory = os.path.join(cover_root, entity_type, cover_guid[:2])
    original = os.path.join(directory, cover_guid)
    written = []
    try:
        _atomic_write(original, image_bytes)
        written.append(original)
        for size in _VARIANT_SIZES.get(entity_type, ()):
            path = os.path.join(directory, "%s_w%s.jpg" % (cover_guid, size))
            _atomic_write(path, _resize_jpeg(image_bytes, size))
            written.append(path)
    except Exception as error:
        for path in written:
            try:
                os.unlink(path)
            except OSError:
                pass
        return "封面缩略图生成或写入失败: %s" % error
    return None


def remove_cover_files(cover_root, entity_type, cover_guid):
    """删除原图及关联缩略图；track 类型没有官方缩略图。"""
    if not cover_guid:
        return
    directory = os.path.join(cover_root, entity_type, str(cover_guid)[:2])
    names = [str(cover_guid)] + [
        "%s_w%s.jpg" % (cover_guid, size)
        for size in _VARIANT_SIZES.get(entity_type, ())
    ]
    for name in names:
        path = os.path.join(directory, name)
        try:
            if os.path.exists(path):
                os.unlink(path)
        except OSError:
            pass
