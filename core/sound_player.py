"""播放音效：优先 QtMultimedia，失败时退回 winsound（仅 wav）。"""

import os
import sys

from PyQt6.QtCore import QTimer, QUrl


_players = []


def _multimedia():
    try:
        from PyQt6.QtMultimedia import (
            QAudioOutput,
            QMediaPlayer,
            QSoundEffect,
        )
    except Exception:
        return None

    return QSoundEffect, QMediaPlayer, QAudioOutput


def _drop(player):
    if player in _players:
        _players.remove(player)

    try:
        player.deleteLater()
    except Exception:
        pass


def _fallback(path):
    """没有 QtMultimedia 时，Windows 上至少把 wav 放出来。"""
    if not sys.platform.startswith("win"):
        return False

    if not path.lower().endswith(".wav"):
        return False

    try:
        import winsound

        winsound.PlaySound(
            path,
            winsound.SND_FILENAME | winsound.SND_ASYNC,
        )
        return True
    except Exception as exc:
        print("winsound playback failed:", exc)
        return False


def play_sound(path, volume=1.0):
    """播放一个音频文件；返回是否成功发起播放。"""
    path = str(path or "")

    if not path or not os.path.isfile(path):
        return False

    try:
        volume = max(0.0, min(1.0, float(volume)))
    except (TypeError, ValueError):
        volume = 1.0

    backend = _multimedia()

    if backend is None:
        return _fallback(path)

    sound_effect, media_player, audio_output = backend

    try:
        if path.lower().endswith(".wav"):
            effect = sound_effect()
            effect.setSource(QUrl.fromLocalFile(path))
            effect.setVolume(volume)
            effect.play()
            _players.append(effect)
            QTimer.singleShot(6000, lambda: _drop(effect))
            return True

        player = media_player()
        output = audio_output()
        output.setVolume(volume)
        player.setAudioOutput(output)
        player.setSource(QUrl.fromLocalFile(path))
        player.play()
        _players.append(player)
        QTimer.singleShot(8000, lambda: _drop(player))
        return True

    except Exception as exc:
        print(
            "QtMultimedia playback failed:",
            type(exc).__name__,
            exc,
        )
        return _fallback(path)


def stop_all():
    for player in list(_players):
        try:
            player.stop()
        except Exception:
            pass

        _drop(player)
