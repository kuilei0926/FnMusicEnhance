#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""搜索平台实现包。导入时把各平台模块挂到 SOURCE_REGISTRY 的 impl。"""
from ..sources import SOURCE_REGISTRY
from . import (amll, apple, kugou, kuwo, lrcshare, lrclib, musicbrainz,
               musixmatch, netease, petitlyrics, qq, simpmusic, soda, spotify,
               unison)

for _sid, _module in {
    "netease": netease, "qq": qq, "kugou": kugou, "soda": soda,
    "apple": apple, "kuwo": kuwo, "lrcshare": lrcshare,
    "musicbrainz": musicbrainz, "lrclib": lrclib,
    "musixmatch": musixmatch, "petitlyrics": petitlyrics,
    "simpmusic": simpmusic, "spotify": spotify, "unison": unison,
    "amll": amll,
}.items():
    SOURCE_REGISTRY[_sid]["impl"] = _module
