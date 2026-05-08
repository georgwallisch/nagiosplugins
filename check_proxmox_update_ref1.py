#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Refactored Proxmox PVE monitoring plugin (nagiosplugin-conform)
Focus: clean context usage, single-responsibility evaluation, predictable states
"""

import argparse
import sys
import logging
from proxmoxer import ProxmoxAPI
import nagiosplugin

logging.basicConfig(stream=sys.stdout)
_log = logging.getLogger(__name__)


# -----------------------------
# Resource
# -----------------------------

class ProxmoxUpdates(nagiosplugin.Resource):
    """Fetch update information from Proxmox"""

    def __init__(self, host, username, password, node, verify_ssl=False):
        self.host = host
        self.username = username
        self.password = password
        self.node = node
        self.verify_ssl = verify_ssl

        self.proxmox = ProxmoxAPI(
            host,
            user=username,
            password=password,
            verify_ssl=verify_ssl
        )

    def probe(self):
        total = 0
        optional = 0

        for pkg in self.proxmox.nodes(self.node).apt.update.get():
            total += 1
            if pkg.get('Priority') == 'optional':
                optional += 1

        normal = total - optional

        _log.debug("Updates: total=%s optional=%s normal=%s", total, optional, normal)

        yield nagiosplugin.Metric('updates_total', total)
        yield nagiosplugin.Metric('updates_optional', optional)
        yield nagiosplugin.Metric('updates_normal', normal)


# -----------------------------
# Context (single point of truth)
# -----------------------------

class UpdatesContext(nagiosplugin.Context):
    """Evaluate update metrics collectively"""

    def evaluate(self, metric, resource):
        # defer decision to finalize()
        return self.result_cls(nagiosplugin.Ok, None, metric)

    def finalize(self, results):
        total = optional = normal = 0

        for r in results:
            if r.metric.name == 'updates_total':
                total = r.metric.value
            elif r.metric.name == 'updates_optional':
                optional = r.metric.value
            elif r.metric.name == 'updates_normal':
                normal = r.metric.value

        if total is None:
            return nagiosplugin.Result(nagiosplugin.Unknown, "No update data")

        if normal > 0:
            return nagiosplugin.Result(
                nagiosplugin.Critical,
                f"{normal} normal updates available ({total} total)"
            )

        if optional > 0:
            return nagiosplugin.Result(
                nagiosplugin.Warn,
                f"{optional} optional updates available ({total} total)"
            )

        return nagiosplugin.Result(
            nagiosplugin.Ok,
            "System up to date"
        )


# -----------------------------
# Summary
# -----------------------------

class UpdatesSummary(nagiosplugin.Summary):
    def ok(self, results):
        return self._build(results)

    def warning(self, results):
        return self._build(results)

    def critical(self, results):
        return self._build(results)

    def unknown(self, results):
        return self._build(results)

    def _build(self, results):
        total = optional = normal = 0

        for r in results:
            if r.metric.name == 'updates_total':
                total = r.metric.value
            elif r.metric.name == 'updates_optional':
                optional = r.metric.value
            elif r.metric.name == 'updates_normal':
                normal = r.metric.value

        if normal > 0:
            return f"{normal} normal updates available ({total} total)"

        if optional > 0:
            return f"{optional} optional updates available ({total} total)"

        return "System up to date"


# -----------------------------
# CLI
# -----------------------------

@nagiosplugin.guarded
def main():
    parser = argparse.ArgumentParser()

    parser.add_argument('-H', '--host', required=True)
    parser.add_argument('-N', '--node', required=True)
    parser.add_argument('-u', '--username', default='root@pam')
    parser.add_argument('-p', '--password', required=True)
    parser.add_argument('-S', '--verify-ssl', action='store_true')
    parser.add_argument('-v', '--verbose', action='count', default=0)

    args = parser.parse_args()

    loglevel = min(args.verbose, 4)
    _log.setLevel([logging.CRITICAL, logging.ERROR, logging.WARNING, logging.INFO, logging.DEBUG][loglevel])

    check = nagiosplugin.Check(
        ProxmoxUpdates(args.host, args.username, args.password, args.node, args.verify_ssl),
        UpdatesContext('updates'),
        UpdatesSummary()
    )

    check.main()


if __name__ == '__main__':
    main()
