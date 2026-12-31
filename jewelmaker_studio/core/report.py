import time

import bpy

from .i18n import tr

LEVELS = {"OK": "[ок]", "INFO": "     ", "WARN": "[!] ", "ERROR": "[X] "}


REPORTS, PASSPORTS = ("Отчёт Jewelmaker", "Jewelmaker report"), ("Паспорт: ", "Passport: ")


def text_block(names, tail="", create=True):
    tx = next((t for t in (bpy.data.texts.get(n + tail) for n in names) if t is not None), None)
    if tx is None:
        return bpy.data.texts.new(tr(names[0]) + tail) if create else None
    if tx.name != tr(names[0]) + tail:
        tx.name = tr(names[0]) + tail
    return tx


class Report:
    def __init__(self, title):
        self.title, self.lines = tr(title), []

    def add(self, level, text):
        self.lines.append((level, tr(text)))
        return self

    def ok(self, t):
        return self.add("OK", t)

    def info(self, t):
        return self.add("INFO", t)

    def warn(self, t):
        return self.add("WARN", t)

    def error(self, t):
        return self.add("ERROR", t)

    @property
    def errors(self):
        return sum(1 for a, _ in self.lines if a == "ERROR")

    @property
    def warnings(self):
        return sum(1 for a, _ in self.lines if a == "WARN")

    def summary(self):
        if self.errors:
            return tr(f"{self.title}: ошибок {self.errors}, предупреждений {self.warnings}")
        return tr(f"{self.title}: предупреждений {self.warnings}" if self.warnings else f"{self.title}: замечаний нет")

    def as_text(self):
        head = f"{self.title}\n{time.strftime('%d.%m.%Y %H:%M')}\n{'-' * 60}\n"
        return head + "\n".join(f"{tr(LEVELS[a])} {t}" for a, t in self.lines) + f"\n{'-' * 60}\n{self.summary()}\n"

    def show(self, context):
        s = context.scene.jms
        s.report_title = self.summary()
        s.report.clear()
        for a, t in self.lines[:60]:
            r = s.report.add()
            r.level, r.text = a, t
        tx = text_block(REPORTS)
        tx.clear()
        tx.write(self.as_text())
        return self
