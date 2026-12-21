"""Store the Gemini credential in the user's macOS Keychain."""
from __future__ import annotations

import ctypes as C
import json
import sys
from contextlib import ExitStack

SERVICE = "dev.ghostuser.gemini"
ACCOUNT = "api"
NOT_FOUND = -25300
DUPLICATE = -25299


class KeychainError(RuntimeError):
    pass


class Keychain:
    def __init__(self):
        if sys.platform != "darwin":
            raise KeychainError("이 플랫폼은 macOS Keychain을 지원하지 않습니다.")
        try:
            self.security = C.CDLL("/System/Library/Frameworks/Security.framework/Security")
            self.core = C.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        except OSError as error:
            raise KeychainError("macOS Keychain을 열 수 없습니다.") from error
        pointer = C.c_void_p
        self.core.CFStringCreateWithCString.argtypes = [pointer, C.c_char_p, C.c_uint32]
        self.core.CFStringCreateWithCString.restype = pointer
        self.core.CFDataCreate.argtypes = [pointer, pointer, C.c_long]
        self.core.CFDataCreate.restype = pointer
        self.core.CFDataGetLength.argtypes = [pointer]
        self.core.CFDataGetLength.restype = C.c_long
        self.core.CFDataGetBytePtr.argtypes = [pointer]
        self.core.CFDataGetBytePtr.restype = pointer
        self.core.CFDictionaryCreate.argtypes = [
            pointer, C.POINTER(pointer), C.POINTER(pointer), C.c_long, pointer, pointer
        ]
        self.core.CFDictionaryCreate.restype = pointer
        self.core.CFRelease.argtypes = [pointer]
        self.core.CFRelease.restype = None
        for name, argtypes in {
            "SecItemAdd": [pointer, C.POINTER(pointer)],
            "SecItemUpdate": [pointer, pointer],
            "SecItemCopyMatching": [pointer, C.POINTER(pointer)],
            "SecItemDelete": [pointer],
        }.items():
            method = getattr(self.security, name)
            method.argtypes = argtypes
            method.restype = C.c_int32

    def constant(self, name):
        return C.c_void_p.in_dll(self.security, name).value

    def owned(self, stack, ref):
        if not ref:
            raise KeychainError("Keychain 데이터를 만들 수 없습니다.")
        stack.callback(self.core.CFRelease, ref)
        return ref

    def string(self, stack, value):
        return self.owned(stack, self.core.CFStringCreateWithCString(
            None, value.encode(), 0x08000100
        ))

    def data(self, stack, value):
        buffer = C.create_string_buffer(value)
        return self.owned(stack, self.core.CFDataCreate(None, buffer, len(value)))

    def dictionary(self, stack, entries):
        keys = (C.c_void_p * len(entries))(*(key for key, _ in entries))
        values = (C.c_void_p * len(entries))(*(value for _, value in entries))
        key_callbacks = C.addressof(C.c_byte.in_dll(self.core, "kCFTypeDictionaryKeyCallBacks"))
        value_callbacks = C.addressof(C.c_byte.in_dll(self.core, "kCFTypeDictionaryValueCallBacks"))
        return self.owned(stack, self.core.CFDictionaryCreate(
            None, keys, values, len(entries), key_callbacks, value_callbacks
        ))

    def query(self, stack):
        return [
            (self.constant("kSecClass"), self.constant("kSecClassGenericPassword")),
            (self.constant("kSecAttrService"), self.string(stack, SERVICE)),
            (self.constant("kSecAttrAccount"), self.string(stack, ACCOUNT)),
        ]

    @staticmethod
    def check(status):
        if status:
            raise KeychainError(f"macOS Keychain 작업 실패 (OSStatus {status})")

    def load(self):
        with ExitStack() as stack:
            entries = self.query(stack) + [
                (self.constant("kSecReturnData"), C.c_void_p.in_dll(self.core, "kCFBooleanTrue").value),
                (self.constant("kSecMatchLimit"), self.constant("kSecMatchLimitOne")),
            ]
            result = C.c_void_p()
            status = self.security.SecItemCopyMatching(self.dictionary(stack, entries), C.byref(result))
            if status == NOT_FOUND:
                return None
            self.check(status)
            self.owned(stack, result.value)
            raw = C.string_at(self.core.CFDataGetBytePtr(result), self.core.CFDataGetLength(result))
            try:
                credential = json.loads(raw)
                key, model = credential["key"], credential["model"]
                if not isinstance(key, str) or not isinstance(model, str):
                    raise ValueError()
                return key, model
            except (KeyError, TypeError, ValueError) as error:
                raise KeychainError("저장된 Gemini 설정 형식이 올바르지 않습니다.") from error

    def save(self, key, model):
        with ExitStack() as stack:
            entries = self.query(stack)
            query = self.dictionary(stack, entries)
            value = self.data(stack, json.dumps({"key": key, "model": model}).encode())
            update = self.dictionary(stack, [(self.constant("kSecValueData"), value)])
            status = self.security.SecItemUpdate(query, update)
            if status == NOT_FOUND:
                status = self.security.SecItemAdd(self.dictionary(
                    stack, entries + [(self.constant("kSecValueData"), value)]
                ), None)
                if status == DUPLICATE:
                    status = self.security.SecItemUpdate(query, update)
            self.check(status)

    def forget(self):
        with ExitStack() as stack:
            status = self.security.SecItemDelete(self.dictionary(stack, self.query(stack)))
            if status != NOT_FOUND:
                self.check(status)


def load_credentials():
    return Keychain().load()


def save_credentials(key, model):
    Keychain().save(key, model)


def forget_credentials():
    Keychain().forget()
