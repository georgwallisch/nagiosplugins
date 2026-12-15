#!/usr/bin/python3
# -*- coding: utf-8 -*-

""" This is a monitoring plugin for Proxmox PVE

Part of the gw nagio plugins:
https://github.com/georgwallisch/nagiosplugins

Copyright (c) 2026 Georg Wallisch
License: MIT
"""

__author__ = "Georg Wallisch"
__contact__ = "gw@phpco.de"
__copyright__ = "Copyright © 2026 by Georg Wallisch"
__credits__ = ["Georg Wallisch"]
__date__ = "2026/12/12"
__deprecated__ = False
__email__ =  "gw@phpco.de"
__license__ = "MIT"
__maintainer__ = "Georg Wallisch"
__status__ = "beta"
__version__ = "0.5"
__doc__= "Proxmox PVE monitoring plugin"


import argparse
import sys, os
from proxmoxer import ProxmoxAPI
import nagiosplugin
import logging
import urllib3
import traceback  


logging.basicConfig(stream=sys.stdout) #, encoding='utf-8'
_log = logging.getLogger(__name__)
LOG_LEVELS = ["CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"]

MEM_BASE_UNITS = {'B': 1, 'KiB': 1024, 'MiB': 1048576, 'GiB': 1073741824, 'TiB': 1099511627776, 'KB': 1000, 'MB': 1000000, 'GB': 1000000000, 'TB': 1000000000000}
MEM_BASE_UNIT = 'B'
DEFAULT_TIMEOUT = 10

class ProxmoxContext(nagiosplugin.Context):

    def __init__(self, name, fmt_metric=None, result_cls=nagiosplugin.Result):
         super(ProxmoxContext, self).__init__(name, fmt_metric, result_cls)

    def evaluate(self, metric, resource):       
        
        if metric.value is None:
            _log.debug('Metric value is NONE!')
            return self.result_cls(nagiosplugin.Unknown, None, metric)
        elif self.name == 'subscription_status':
            self.fmt_metric = 'Subscription Status is ' + metric.value
            _log.debug('Subscription seems to be %s',metric.value)
            if metric.value == "active":            
                return self.result_cls(nagiosplugin.Ok, None, metric)
            else:
                return self.result_cls(nagiosplugin.Warn, None, metric)         
        elif self.name == 'node_status':
            self.fmt_metric = 'Node Status'
            if metric.value == 1:
                _log.debug('Node seems to be online')
                return self.result_cls(nagiosplugin.Ok, None, metric)
            else:
                _log.debug('Node seems to be offline!')
                return self.result_cls(nagiosplugin.Critical, None, metric)
        elif self.name == 'service_status':
            self.fmt_metric = 'Service Status'
            if metric.value == 1:
                _log.debug('Service seems to be online')
                return self.result_cls(nagiosplugin.Ok, None, metric)
            else:
                _log.debug('Service seems to be offline!')
                return self.result_cls(nagiosplugin.Critical, None, metric)
        elif self.name == 'vm_status':
            if metric.value is not None:
                self.fmt_metric = 'Guest Status is ' + metric.value
                _log.debug('Guest seems to be ' + metric.value)
            else:
                self.fmt_metric = 'Guest not found!'
                _log.debug('Guest not found!')         
            if metric.value == 'running':
                return self.result_cls(nagiosplugin.Ok, None, metric)
            elif metric.value == 'stopped':
                return self.result_cls(nagiosplugin.Critical, None, metric)
            else:
                return self.result_cls(nagiosplugin.Unknown, None, metric)
            
        _log.debug('Dunno what metric is all about?!')
        return self.result_cls(nagiosplugin.Unknown, None, metric)


class ProxmoxMemoryContext(nagiosplugin.ScalarContext):

    def evaluate(self, metric, resource):
        value = metric.value

        if value is None:
            return self.result_cls(nagiosplugin.Unknown, "No data", metric)

        if value not in self.critical:
            return self.result_cls(
                nagiosplugin.Critical,
                f"RAM usage critical: {value:.2f}%",
                metric
            )

        if value not in self.warning:
            return self.result_cls(
                nagiosplugin.Warn,
                f"RAM usage warning: {value:.2f}%",
                metric
            )

        return self.result_cls(
            nagiosplugin.Ok,
            f"RAM usage OK: {value:.2f}%",
            metric
        )     


class NoopContext(nagiosplugin.Context):
    
    def evaluate(self, metric, resource):
        return self.result_cls(
            nagiosplugin.Ok,
            None, # f"{metric.name}={metric.value}",
            metric
        )
        

def _plural(n, word):
    return "{0} {1}{2}".format(n, word, '' if n == 1 else 's')


class UpdatesSummary(nagiosplugin.Summary):

    def ok(self, results):
        return self._build(results)

    def problem(self, results):
        return self._build(results)

    def _build(self, results):
        total = None
        optional = None
        normal = None

        for r in results:
            if r.metric.name == 'updates_total':
                total = r.metric.value
            elif r.metric.name == 'updates_optional':
                optional = r.metric.value
            elif r.metric.name == 'updates_normal':
                normal = r.metric.value

        if total is None:
            return "No update data"

        if normal:
            msg = "{0} available".format(_plural(normal, 'normal update'))
            if optional:
                msg += " (+ {0} optional)".format(optional)
            return msg

        if optional:
            return "{0} available".format(_plural(optional, 'optional update'))

        return "System up to date"
        
class MemorySummary(nagiosplugin.Summary):
    
    def ok(self, results):
        return self._build(results)

    def problem(self, results):
        return self._build(results)

    def _build(self, results):
        rate = None
        used = None
        maxmem = None
    
        for r in results:
            if r.metric.name == 'ram_pct':
                rate = r.metric.value
            elif r.metric.name == 'ram_used':
                used = r.metric.value
            elif r.metric.name == 'ram_max':
                maxmem = r.metric.value
    
        if rate is None and used is not None and maxmem:
            rate = used / maxmem * 100
    
        if rate is not None and used is not None and maxmem is not None:
            return f"RAM usage: {rate:.2f}% ({used} / {maxmem} {MEM_BASE_UNIT})"
    
        if rate is not None:
            return f"RAM usage: {rate:.2f}%"
    
        return "No memory data"

SUBSCRIPTION_STATES = {
    'active':    (nagiosplugin.Ok,       'Subscription is active'),
    'new':       (nagiosplugin.Warn,     'Subscription key entered but not yet activated'),
    'notfound':  (nagiosplugin.Warn,     'No subscription found'),
    'invalid':   (nagiosplugin.Critical, 'Subscription key is invalid'),
    'expired':   (nagiosplugin.Critical, 'Subscription has expired'),
    'suspended': (nagiosplugin.Critical, 'Subscription is suspended'),
}

class SubscriptionContext(nagiosplugin.Context):

    def __init__(self, name, allow_none=False):
        super().__init__(name)
        self.allow_none = allow_none

    def evaluate(self, metric, resource):
        status = metric.value
        if status is None:
            self.fmt_metric = 'No subscription data'
            return self.result_cls(nagiosplugin.Unknown, None, metric)

        state, text = SUBSCRIPTION_STATES.get(
            status, (nagiosplugin.Unknown, "Unknown subscription status '{0}'".format(status)))

        if status == 'notfound' and self.allow_none:
            state = nagiosplugin.Ok

        self.fmt_metric = text
        return self.result_cls(state, None, metric)


class Proxmox(nagiosplugin.Resource):
    
    def __init__(self, host, node, auth, verify_ssl=False):
        self.host = host
        self.node = node                
        self.verify_ssl = verify_ssl
        self._guests = None
        _log.debug('Host: %s', host)
        _log.debug('Node: %s', node)
        _log.debug('Auth: %s', 'token' if 'token_name' in auth else 'password')
        try:
            if not verify_ssl:
                urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
            self.proxmox = ProxmoxAPI(host, verify_ssl=verify_ssl, **auth)
        except Exception as e:
            print("ProxmoxAPI error: {0}".format(e))
            raise          
                    
    @property
    def name(self):
        return 'PVE NODE'
        
    @property
    def guests(self):
        """Dict: vmid -> {'name': ..., 'kind': 'qemu'|'lxc', 'status': ...}"""
        if self._guests is None:
            guests = {}
            node = self.proxmox.nodes(self.node)
            for kind in ('qemu', 'lxc'):
                for s in getattr(node, kind).get():
                    guests[s['vmid']] = {
                        'name': s.get('name'),
                        'kind': kind,
                        'status': s.get('status'),
                    }
            self._guests = guests
        return self._guests
        
    def find_guest(self, name=None, vmid=None):
        """Return the vmid of a guest (name takes precedence), or None if not found."""
        if name is not None:
            matches = [i for i, g in self.guests.items() if g['name'] == name]
            if len(matches) > 1:
                raise ValueError("Guest name '{0}' is not unique (IDs: {1}), use the ID instead".format(
                    name, ', '.join(str(i) for i in sorted(matches))))
            return matches[0] if matches else None
        if vmid is not None:
            return vmid if vmid in self.guests else None
        return None
       
    def list_nodes(self):
        nodes = []
        for s in self.proxmox.nodes.get():
            nodes.append(s['node'])
        return nodes
                        
    def _format_guests(self, kind=None):
        """Formatted lines for all guests, optionally only of one kind ('qemu' or 'lxc')."""
        return ["{0} ({1}, {2})".format(g['name'] or '(unnamed)', i, g['kind'])
                for i, g in sorted(self.guests.items())
                if kind is None or g['kind'] == kind]

    def list_guests(self):
        return self._format_guests()

    def list_vms(self):
        return self._format_guests('qemu')

    def list_lxc(self):
        return self._format_guests('lxc')
        
    def list_services(self):
        services = []
        for s in self.proxmox.nodes(self.node).services.get():
            services.append(s['name'])
        return services
        
    def probe(self):
        _log.info('Checking status of node: %s', self.node)
        for s in self.proxmox.cluster.status.get():
            _log.debug('Getting node: %s', s['name'])
            if s['name'] == self.node:
                return [nagiosplugin.Metric('node_status', s['online'])]
        _log.debug('Node %s not found!', self.node)
        return [nagiosplugin.Metric('node_status', None)]


class ProxmoxService(Proxmox):
    def __init__(self, host, node, auth, service, verify_ssl=False):
        self.service = service
        super().__init__(host, node, auth, verify_ssl)
        
    @property
    def name(self):
        return 'PVE SERVICE'     
        
    def probe(self):
        _log.info('Checking status of service: %s', self.service)
        for s in self.proxmox.nodes(self.node).services.get():
            if s['name'] == self.service:
                _log.debug('Status of service %s is %s', s['name'], s['state'])
                return [nagiosplugin.Metric('service_status', 1 if s['state'] == 'running' else 0)]
        _log.debug('Service %s not found!', self.service)
        return [nagiosplugin.Metric('service_status', None)]        


class ProxmoxMemoryUsage(Proxmox):
    
    @property
    def name(self):
        return 'PVE MEMORY USAGE'
      
    def probe(self):
        for i in self.proxmox.cluster.resources.get():
            if i['type'] == "node":
                _log.debug('Getting node: %s', i['node'])
                if i['node'] == self.node:
                    base = MEM_BASE_UNITS[MEM_BASE_UNIT]
                    _log.debug('Memory raw value: %i', i['mem'])
                    _log.debug('Memory max value: %i', i['maxmem'])
                    prec = 2 if base > 1 else 0
                    mem = round(i['mem'] / base, prec)
                    pct = round(i['mem'] / i['maxmem'] * 100, 1)
                    maxmem = round(i['maxmem'] / base, prec)
                    _log.debug('Memory rate is: %f', pct)
                    
                    yield nagiosplugin.Metric(
                        'ram_pct',
                        pct,
                        uom='%',
                        min=0,
                        max=100,
                        context='mem_usage_rate'
                    )
                    
                    yield nagiosplugin.Metric(
                        'ram_used',
                        mem,
                        uom=MEM_BASE_UNIT,
                        min=0,
                        max=maxmem,
                        context='mem_usage_total'
                    )
                    
                    yield nagiosplugin.Metric(
                        'ram_max',
                        maxmem,
                        uom=MEM_BASE_UNIT,
                        min=0,
                        context='mem_max'
                    )
         
        
class ProxmoxSubscription(Proxmox):
    
    @property
    def name(self):
        return 'PVE SUBSCRIPTION'
        
    def probe(self):
        _log.info('Checking subscription status of node: %s', self.node)
        sub_status = self.proxmox.nodes(self.node).subscription.get()['status']
        _log.debug('Subscription status is: %s', sub_status)
        return [nagiosplugin.Metric('subscription_status', sub_status)]


class ProxmoxVM(Proxmox):
    def __init__(self, host, node, auth, vmname=None, vmid=None, verify_ssl=False):
        super().__init__(host, node, auth, verify_ssl)
        self.vmname = vmname
        self.vmid = int(vmid) if vmid is not None else None
        
    @property
    def name(self):
        return 'PVE GUEST'
        
    def probe(self):
        vmid = self.find_guest(name=self.vmname, vmid=self.vmid)
        if vmid is None:
            _log.info('Guest %s (%s) not found!', self.vmname, self.vmid)
            return [nagiosplugin.Metric('vm_status', None)]
        return [nagiosplugin.Metric('vm_status', self.guests[vmid]['status'])]
        
class ProxmoxUpdates(Proxmox):
    
    @property
    def name(self):
        return 'PVE UPDATES'
        
    def probe(self):
        _log.info('Checking apt/updates of node: %s', self.node)
        
        optional = 0
        total = 0
        for s in self.proxmox.nodes(self.node).apt.update.get():
            total += 1
            if 'Priority' in s and s['Priority'] == 'optional':
                optional += 1
        updates = total - optional          
        _log.info('Found %i updates (containing %i optional', total, optional)
        return [nagiosplugin.Metric('updates_total', total), nagiosplugin.Metric('updates_optional', optional), nagiosplugin.Metric('updates_normal', updates)]
        
class ProxmoxInventory(Proxmox):

    def __init__(self, host, node, auth, expected, verify_ssl=False):
        super().__init__(host, node, auth, verify_ssl)
        self.expected = set(expected)
        self.missing = set()
        self.unexpected = set()
    
    @property
    def name(self):
        return 'PVE INVENTORY'

    def probe(self):
        found = {g['name'] or str(i) for i, g in self.guests.items()}
        self.missing = self.expected - found
        self.unexpected = found - self.expected
        return [
            nagiosplugin.Metric('vm_count', len(self.guests), min=0, context='inv_count'),
            nagiosplugin.Metric('vm_missing', len(self.missing), min=0, context='inv_missing'),
            nagiosplugin.Metric('vm_unexpected', len(self.unexpected), min=0, context='inv_unexpected'),
        ]

class InventoryContext(nagiosplugin.Context):

    def evaluate(self, metric, resource):
        if self.name == 'inv_missing' and metric.value > 0:
            return self.result_cls(nagiosplugin.Critical,
                                   'missing: ' + ', '.join(sorted(resource.missing)), metric)
        if self.name == 'inv_unexpected' and metric.value > 0:
            return self.result_cls(nagiosplugin.Warn,
                                   'unexpected: ' + ', '.join(sorted(resource.unexpected)), metric)
        return self.result_cls(nagiosplugin.Ok, None, metric)
        
def build_auth(args):
    if args.token_name:
        token_value = args.token_value or os.environ.get('PVE_TOKEN_VALUE')
        if not token_value:
            raise ValueError('--token-name requires --token-value or env PVE_TOKEN_VALUE')
        return {'user': args.username, 'token_name': args.token_name, 'token_value': token_value}
    password = args.password or os.environ.get('PVE_PASSWORD')
    if password:
        return {'user': args.username, 'password': password}
    raise ValueError('Either --token-name (+ token value) or --password is required')

@nagiosplugin.guarded
def main():
    verbose = 0
    global MEM_BASE_UNIT
    
    try:        
        argp = argparse.ArgumentParser(description=__doc__)
        
        argp.add_argument('-H', '--host', metavar='ADDRESS', required=True, help='Proxmox host name or IP Address')
        argp.add_argument('-N', '--node', metavar='NODENAME', help='Proxmox node name (e.g. \'pmx\' or \'pve\')')
        argp.add_argument('-u', '--username', metavar='USER', default='root@pam', help='Proxmox user name')
        argp.add_argument('-p', '--password', metavar='PASSWD', help='Password (visible in the process list; prefer the environment variable PVE_PASSWORD)')
        argp.add_argument('-T', '--token-name', metavar='TOKENID', help='API token name (the part after "!"), e.g. icinga')
        argp.add_argument('-X', '--token-value', metavar='SECRET', help='API token secret. Note: a secret passed on the command line is visible in the process list (ps); prefer the environment variable PVE_TOKEN_VALUE.')
        argp.add_argument('-m', '--mem-usage', action='store_true', help='Check memory usage of NODE as percentage')
        argp.add_argument('-M', '--mem-usage-total', action='store_true', help='Check memory usage of NODE as absolute value')
        argp.add_argument('-B', '--mem-base-unit', metavar='BASEUNIT', help="Memory base unit. Possible values are {0} (default: {1})".format(', '.join(MEM_BASE_UNITS), MEM_BASE_UNIT))
        argp.add_argument('-w', '--warning', metavar='RANGE', default='', help='Return warning if value is outside RANGE')
        argp.add_argument('-c', '--critical', metavar='RANGE', default='', help='return critical if value is outside RANGE')
        argp.add_argument('-t', '--timeout', metavar='SECONDS', type=int, default=DEFAULT_TIMEOUT, help="Seconds before connection times out (default: {0})".format(DEFAULT_TIMEOUT))
        argp.add_argument('-S', '--verify-ssl', action='store_true', help='Only use if you have set up valid SSL certificates')
        argp.add_argument('-s', '--service', metavar='NAME', help='Check status of SERVICE')
        argp.add_argument('-b', '--sub-status', action='store_true', help='Check Proxmox subscription status')
        argp.add_argument('--allow-no-subscription', action='store_true', help="Treat status 'notfound' (no subscription) as OK")
        argp.add_argument('-v', '--verbose', action='count', default=0, help='increase output verbosity (use up to 4 times)')
        argp.add_argument('-i', '--vmid', metavar='VMID', help='Virtual machine or container ID (vmid) to check')
        argp.add_argument('-n', '--name', metavar='NAME', help='Virtual machine or container name to check')
        argp.add_argument('-a', '--updates', action='store_true', help='Check for updates')
        argp.add_argument('-e', '--expect-vms', metavar='NAME[,NAME...]', help='Comma-separated names of expected VMs/containers: CRITICAL if one is missing, WARNING if an unknown one exists')
        argp.add_argument('--list-nodes', action='store_true', help='List all nodes')
        argp.add_argument('--list-guests', action='store_true', help='List all guest (virtual machines or container) on node')
        argp.add_argument('--list-vms', action='store_true', help='List all QEMU virtual machines on node')
        argp.add_argument('--list-lxc', action='store_true', help='List all LXC containers on node')
        argp.add_argument('--list-services', action='store_true', help='List all services')
        argp.add_argument('-V', '--version', action='version', version=__version__)

        args = argp.parse_args()
        
        verbose = args.verbose
    
        loglevel = min(args.verbose, len(LOG_LEVELS)-1)
        _log.setLevel(LOG_LEVELS[loglevel])
                
        _log.debug("Verbosity is set to {0}".format(args.verbose))
        _log.info("Log Level is set to {0} ({1})".format(loglevel, LOG_LEVELS[loglevel]))
        _log.info("Timeout is set to {0}".format(args.timeout))

        auth = build_auth(args)
            
        listings = [
            (args.list_nodes,    'list_nodes',    "all nodes on {0}".format(args.host)),
            (args.list_guests,   'list_guests',   "all guests (VMs and containers) of node {0}".format(args.node)),
            (args.list_vms,      'list_vms',      "all QEMU VMs of node {0}".format(args.node)),
            (args.list_lxc,      'list_lxc',      "all LXC containers of node {0}".format(args.node)),
            (args.list_services, 'list_services', "all services of node {0}".format(args.node)),
        ]

        for enabled, method, title in listings:
            if not enabled:
                continue
            if method != 'list_nodes' and not args.node:
                raise ValueError("No node name given. Use option '--list-nodes' to get a list of all nodes on host {0}".format(args.host))
            items = getattr(Proxmox(args.host, args.node, auth, args.verify_ssl), method)()
            print("\nList of {0}:\n".format(title))
            for e in items:
                print("* {0}".format(e))
            print("\nUNKNOWN: diagnostic output only, no check performed")
            sys.exit(3)
            
        if not args.node:
            raise ValueError("No node name (e.g. \'pmx\' or \'pve\') given. Use option '--list-nodes' to get a list of all nodes on host {0}".format(args.host))
          
        if args.mem_base_unit:
            if args.mem_base_unit not in MEM_BASE_UNITS:
                raise ValueError("Invalid memory base unit '{0}', valid: {1}".format(args.mem_base_unit, ', '.join(MEM_BASE_UNITS)))
            MEM_BASE_UNIT = args.mem_base_unit
            _log.info("MEM_BASE_UNIT set to %s", MEM_BASE_UNIT)          
    
        if args.service:
            check = nagiosplugin.Check(ProxmoxService(args.host, args.node, auth, args.service, args.verify_ssl), ProxmoxContext('service_status'))
        elif args.mem_usage:
            check = nagiosplugin.Check(
                ProxmoxMemoryUsage(args.host, args.node, auth, args.verify_ssl),                
                ProxmoxMemoryContext('mem_usage_rate', args.warning, args.critical),
                NoopContext('mem_usage_total'),
                NoopContext('mem_max'),
                MemorySummary()
            )
        elif args.mem_usage_total:
            check = nagiosplugin.Check(
                ProxmoxMemoryUsage(args.host, args.node, auth, args.verify_ssl),
                nagiosplugin.ScalarContext('mem_usage_total', args.warning, args.critical),
                NoopContext('mem_usage_rate'),
                NoopContext('mem_max')
            )
        elif args.sub_status:
            check = nagiosplugin.Check(ProxmoxSubscription(args.host, args.node, auth, args.verify_ssl), SubscriptionContext('subscription_status', args.allow_no_subscription))
        elif args.updates:
            check = nagiosplugin.Check(
                ProxmoxUpdates(args.host, args.node, auth, args.verify_ssl),
                nagiosplugin.ScalarContext('updates_total'),
                nagiosplugin.ScalarContext('updates_optional', warning='0'),
                nagiosplugin.ScalarContext('updates_normal', critical='0'),
                UpdatesSummary()
            )
        elif args.expect_vms:
            expected = [n.strip() for n in args.expect_vms.split(',') if n.strip()]
            check = nagiosplugin.Check(
                ProxmoxInventory(args.host, args.node, auth, expected, args.verify_ssl),
                NoopContext('inv_count'),
                InventoryContext('inv_missing'),
                InventoryContext('inv_unexpected')
            )
        elif args.name:
            _log.debug("VM Name is set to {0}".format(args.name))
            check = nagiosplugin.Check(ProxmoxVM(args.host, args.node, auth, vmname=args.name, verify_ssl=args.verify_ssl), ProxmoxContext('vm_status'))
        elif args.vmid:
            _log.debug("VMID is set to {0}".format(args.vmid))
            check = nagiosplugin.Check(ProxmoxVM(args.host, args.node, auth, vmid=args.vmid, verify_ssl=args.verify_ssl), ProxmoxContext('vm_status'))
        else:
            check = nagiosplugin.Check(Proxmox(args.host, args.node, auth, args.verify_ssl), ProxmoxContext('node_status'))
            
        check.main(args.verbose, args.timeout)
                                                                      
    except KeyboardInterrupt:
        print("\nAbbruch durch Benutzer Ctrl+C")
    except Exception as e:
        print("UNKNOWN: {0}".format(e))
        if verbose >= 3:
            traceback.print_exc(file=sys.stdout)
        sys.exit(3)



if __name__ == '__main__':
    main()