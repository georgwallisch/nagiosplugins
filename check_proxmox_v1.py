#!/usr/bin/python3
# -*- coding: utf-8 -*-

""" This is a monitoring plugin for Proxmox PVE
"""

__author__ = "Georg Wallisch"
__contact__ = "gw@phpco.de"
__copyright__ = "Copyright © 2025 by Georg Wallisch"
__credits__ = ["Georg Wallisch"]
__date__ = "2025/07/13"
__deprecated__ = False
__email__ =  "gw@phpco.de"
__license__ = "open source software"
__maintainer__ = "Georg Wallisch"
__status__ = "alpha"
__version__ = "0.2"
__doc__= "Proxmox PVE monitoring plugin"


import argparse
import sys, os
from proxmoxer import ProxmoxAPI
import nagiosplugin
import logging


logging.basicConfig(stream=sys.stdout) #, encoding='utf-8'
_log = logging.getLogger(__name__)
LOG_LEVELS = ["CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"]

MEM_BASE_UNITS = {'B': 1, 'KiB': 1024, 'MiB': 1048576, 'GiB': 1073741824, 'TiB': 1099511627776, 'KB': 1000, 'MB': 1000000, 'GB': 1000000000, 'TB': 1000000000000}
MEM_BASE_UNIT = 'B'


class ProxmoxContext(nagiosplugin.Context):

    def __init__(self, name, fmt_metric=None, result_cls=nagiosplugin.Result):
         super(ProxmoxContext, self).__init__(name, fmt_metric, result_cls)

    def evaluate(self, metric, resource):       
        
        if metric.value is None:
            _log.debug('Metric value is NONE!')
            return self.result_cls(nagiosplugin.Unknown, None, metric)
        elif self.name == 'subscription_status':
            self.fmt_metric = 'Subscription Status is' + metric.value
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
                self.fmt_metric = 'VM Status is ' + metric.value
                _log.debug('VM is seems to be ' + metric.value)
            else:
                self.fmt_metric = 'VM not found!'
                _log.debug('VM not found!')         
            if metric.value == 'running':
                return self.result_cls(nagiosplugin.Ok, None, metric)
            elif metric.value == 'stopped':
                return self.result_cls(nagiosplugin.Critical, None, metric)
            else:
                return self.result_cls(nagiosplugin.Unknown, None, metric)
            
        _log.debug('Dunno what metric is all about?!')
        return self.result_cls(nagiosplugin.Unknown, None, metric)


class ProxmoxUpdatesContext(nagiosplugin.Context):

    def evaluate(self, metric, resource):
        return self.result_cls(nagiosplugin.Ok, None, metric)


class ProxmoxMemoryContext(nagiosplugin.Context):

    def __init__(self, name, warning=None, critical=None):
        super().__init__(name)
        self.warning = nagiosplugin.Range(warning) if warning else None
        self.critical = nagiosplugin.Range(critical) if critical else None

    def evaluate(self, metric, resource):
        value = metric.value

        if value is None:
            return self.result_cls(nagiosplugin.Unknown, "No data", metric)

        if self.critical and value not in self.critical:
            return self.result_cls(
                nagiosplugin.Critical,
                f"RAM usage critical: {value:.2f}%",
                metric
            )

        if self.warning and value not in self.warning:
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

        # 🔥 deine Logik:
        if normal and normal > 0:
            return f"{normal} normal updates available ({total} total)"

        if optional and optional > 0:
            return f"{optional} optional updates available ({total} total)"

        return "System up to date"
        
class MemorySummary(nagiosplugin.Summary):
    
    def ok(self, results):
        return self._build(results)

    def warning(self, results):
        return self._build(results)

    def critical(self, results):
        return self._build(results)

    def unknown(self, results):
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
    
        # 👉 fallback: wenn rate fehlt, aber used/max da sind
        if rate is None and used is not None and maxmem:
            rate = used / maxmem * 100
    
        if rate is not None and used is not None and maxmem is not None:
            return f"RAM usage: {rate:.2f}% ({used} / {maxmem} B)"
    
        if rate is not None:
            return f"RAM usage: {rate:.2f}%"
    
        return "No memory data"


class Proxmox(nagiosplugin.Resource):
    
    def __init__(self, host, username, password, node, verify_ssl=False):
                
        self.node = node
        self.host = host                                          
        self.username = username
        self.password = password
        self.verify_ssl = verify_ssl
        
        _log.debug('Host: %s', self.host)
        _log.debug('User (Pw): %s (%a)', self.username, self.password)
        _log.debug('Node: %s', self.node)
        _log.debug('verify_ssl is set to %s', self.verify_ssl)
        
        try:
            self.proxmox = ProxmoxAPI(self.host, user=self.username, password=self.password, verify_ssl=self.verify_ssl)
        except Exception as e:
            print("ProxmoxAPI error: {0}".format(e))
            raise
        
    def list_nodes(self):
        nodes = []
        for s in self.proxmox.nodes.get():
            nodes.append(s['node'])
        return nodes
                        
    def list_vms(self):
        vms = []
        for s in self.proxmox.nodes(self.node).qemu.get():
            vms.append("{0} ({1})".format(s['name'], s['vmid']))
        return vms
        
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
    
    def __init__(self, host, username, password, node, service, verify_ssl=False):
        self.service = service
        super().__init__(host, username, password, node, verify_ssl)
        
    def probe(self):
        _log.info('Checking status of service: %s', self.service)
        for s in self.proxmox.nodes(self.node).services.get():
            if s['name'] == self.service:
                _log.debug('Status of service %s is %s', s['name'], s['state'])
                return [nagiosplugin.Metric('service_status', s['online'])]
        _log.debug('Service %s not found!', self.service)
        return [nagiosplugin.Metric('service_status', None)]        


class ProxmoxMemoryUsage(Proxmox):
    
    def __init__(self, host, username, password, node, verify_ssl=False):
        super().__init__(host, username, password, node, verify_ssl)
        
    def evaluate(self, metric, resource):
        value = metric.value
    
        if value is None:
            return self.result_cls(nagiosplugin.Unknown, "No data", metric)
    
        msg = f"RAM usage: {value:.2f}%"
    
        if self.critical and value not in self.critical:
            return self.result_cls(nagiosplugin.Critical, msg, metric)
    
        if self.warning and value not in self.warning:
            return self.result_cls(nagiosplugin.Warn, msg, metric)
    
        return self.result_cls(nagiosplugin.Ok, msg, metric)
        
    def probe(self):
        for i in self.proxmox.cluster.resources.get():
            if i['type'] == "node":
                _log.debug('Getting node: %s', i['node'])
                if i['node'] == self.node:
                    base = MEM_BASE_UNITS[MEM_BASE_UNIT]
                    _log.debug('Memory raw value: %i', i['mem'])
                    _log.debug('Memory max value: %i', i['maxmem'])
                    mem = int(round(i['mem'] / (base), 1))
                    pct = round(i['mem'] / i['maxmem'] * 100, 2)
                    maxmem = int(round(i['maxmem'] / (base), 1))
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
                        uom=f" {MEM_BASE_UNIT}",
                        min=0,
                        max=int(maxmem),
                        context='mem_usage_total'
                    )
                    
                    yield nagiosplugin.Metric(
                        'ram_max',
                        maxmem,
                        uom=f" {MEM_BASE_UNIT}",
                        min=0,
                        context='mem_usage_total'
                    )
         
        
class ProxmoxSubscription(Proxmox):
    
    def __init__(self, host, username, password, node, verify_ssl=False):
        super().__init__(host, username, password, node, verify_ssl)
        
    def probe(self):
        _log.info('Checking subscription status of node: %s', self.node)
        sub_status = self.proxmox.nodes(self.node).subscription.get()['status']
        _log.debug('Subscription status is: %s', sub_status)
        return [nagiosplugin.Metric('subscription_status', sub_status)]


class ProxmoxVM(Proxmox):
    
    def __init__(self, host, username, password, node, vmname=None, vmid=None, verify_ssl=False):
        super().__init__(host, username, password, node, verify_ssl)
        self.vmname = vmname
        if vmid is not None:
            self.vmid = int(vmid)
        
    def probe(self):
        _log.info('Checking status of VM %s (%s) on node: %s', self.vmname, self.vmid, self.node)
        for s in self.proxmox.nodes(self.node).qemu.get():
            _log.debug('Checking %s (%i): %s', s['name'], s['vmid'], s['status'])
            if self.vmname is not None and s['name'] == self.vmname:
                _log.debug('Status of VM %s is %s', s['name'], s['status'])
                return [nagiosplugin.Metric('vm_status', s['status'])]
            elif self.vmid is not None and s['vmid'] == self.vmid:
                _log.debug('Status of VMID %i is %s', s['vmid'], s['status'])
                return [nagiosplugin.Metric('vm_status', s['status'])]
        _log.info('VM %s (%i) not found!', self.vmname, self.vmid)
        return [nagiosplugin.Metric('vm_status', None)]


class ProxmoxUpdatesEvalContext(nagiosplugin.Context):
    
    def evaluate(self, metric, resource):

        # wir greifen später über resource auf alle Werte zu
        return self.result_cls(nagiosplugin.Ok, None, metric)

    def finalize(self, results):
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
            return nagiosplugin.Result(nagiosplugin.Unknown, "No update data")

        if normal and normal > 0:
            return nagiosplugin.Result(
                nagiosplugin.Critical,
                f"{normal} normal updates available"
            )

        if optional and optional > 0:
            return nagiosplugin.Result(
                nagiosplugin.Warn,
                f"{optional} optional updates available"
            )

        return nagiosplugin.Result(
            nagiosplugin.Ok,
            "System up to date"
        )


class ProxmoxUpdates(Proxmox):
    
    def __init__(self, host, username, password, node, verify_ssl=False):
        super().__init__(host, username, password, node, verify_ssl)        
        
    def probe(self):
        _log.info('Checking apt/updates of node: %s', self.node)
        
        optional = 0
        total = 0
        for s in self.proxmox.nodes(self.node).apt.update.get():
            total += 1
            if 'Priority' in s and s['Priority'] == 'optional':
                optional += 1
        updates = total - optional          
        _log.info('Found %i updates (containing %i optinal', total, optional)
        return [nagiosplugin.Metric('updates_total', total), nagiosplugin.Metric('updates_optional', optional), nagiosplugin.Metric('updates_normal', updates)]


@nagiosplugin.guarded
def main():
    
    global MEM_BASE_UNIT
    
    try:
        argp = argparse.ArgumentParser(description=__doc__)
        
        argp.add_argument('-H', '--host', metavar='ADDRESS', required=True, help='Proxmox host name or IP Address')
        argp.add_argument('-N', '--node', metavar='NODENAME', required=True, help='Proxmox node name (e.g. \'pmx\' or \'pve\')')
        argp.add_argument('-u', '--username', metavar='USER', default='root@pam', help='Proxmox user name')
        argp.add_argument('-p', '--password', metavar='PASSWD', required=True, help='User\'s password')
        argp.add_argument('-m', '--mem-usage', action='store_true', help='Check memory usage of NODE as percentage')
        argp.add_argument('-M', '--mem-usage-total', action='store_true', help='Check memory usage of NODE as absolute value in Megabytes')
        argp.add_argument('-B', '--mem-base-unit', metavar='BASEUNIT', help="Memory base unit. Possible values are {0} (default: {1}".format(MEM_BASE_UNITS.keys(), MEM_BASE_UNIT))
        argp.add_argument('-w', '--warning', metavar='RANGE', default='', help='Return warning if value is outside RANGE')
        argp.add_argument('-c', '--critical', metavar='RANGE', default='', help='return critical if value is outside RANGE')
        argp.add_argument('-t', '--timeout', metavar='SECONDS', default='10', help='Seconds before connection times out (default: 10)')
        argp.add_argument('-S', '--verify-ssl', action='store_true', help='Only use if you have set up valid SSL certificates')
        argp.add_argument('-s', '--service', metavar='NAME', help='Check status of SERVICE')
        argp.add_argument('-b', '--sub-status', action='store_true', help='Check Proxmox subscription status')
        argp.add_argument('-v', '--verbose', action='count', default=0, help='increase output verbosity (use up to 3 times)')
        argp.add_argument('-i', '--vmid', metavar='VMID', help='Virtual Machine ID (vmid) to check')
        argp.add_argument('-n', '--name', metavar='NAME', help='Virtual Machine name to check')
        argp.add_argument('-a', '--updates', action='store_true', help='Check for updates')
        argp.add_argument('--list-nodes', action='store_true', help='List all nodes')
        argp.add_argument('--list-vms', action='store_true', help='List all virtual machines on node')
        argp.add_argument('--list-services', action='store_true', help='List all services')

        args = argp.parse_args()
        
        loglevel = min(args.verbose, len(LOG_LEVELS)-1)
        _log.setLevel(LOG_LEVELS[loglevel])
                
        _log.debug("Verbosity is set to {0}".format(args.verbose))
        _log.info("Log Level is set to {0} ({1})".format(loglevel, LOG_LEVELS[loglevel]))
        _log.info("Timeout is set to {0}".format(args.timeout))
        
        if args.list_nodes:
            l = Proxmox(args.host, args.username, args.password, args.node, args.verify_ssl).list_nodes()
            print("\nList of all nodes on {0}:\n".format(args.host))
            for e in l:
                print("* {0}".format(e))
            print("\nThat's it!")
            sys.exit(0)
            
        if args.list_vms:
            l = Proxmox(args.host, args.username, args.password, args.node, args.verify_ssl).list_vms()
            print("\nList of all VMs of node {0}:\n".format(args.node))
            for e in l:
                print("* {0}".format(e))
            print("\nThat's it!")
            sys.exit(0)
        
        if args.list_services:
            l = Proxmox(args.host, args.username, args.password, args.node, args.verify_ssl).list_services()
            print("\nList of all Services on {0}:\n".format(args.host))
            for e in l:
                print("* {0}".format(e))
            print("\nThat's it!")
            sys.exit(0)
    
        if args.mem_base_unit:
            if(args.mem_base_unit in MEM_BASE_UNITS):
                MEM_BASE_UNIT = args.mem_base_unit
                _log.info("MEM_BASE_UNIT set to ", MEM_BASE_UNIT)
            else:
                _log.info("Supplied mem base unit is invalid: ", MEM_BASE_UNIT)
    
        if args.service:
            check = nagiosplugin.Check(ProxmoxService(args.host, args.username, args.password, args.node, args.service, args.verify_ssl), ProxmoxContext('service_status'))
        elif args.mem_usage:
            check = nagiosplugin.Check(
                ProxmoxMemoryUsage(args.host, args.username, args.password, args.node, args.verify_ssl),                
                ProxmoxMemoryContext('mem_usage_rate', args.warning, args.critical),
                NoopContext('mem_usage_total'),
                MemorySummary()
            )
        elif args.mem_usage_total:
            check = nagiosplugin.Check(ProxmoxMemoryUsage(args.host, args.username, args.password, args.node, args.verify_ssl), nagiosplugin.ScalarContext('mem_usage_total', args.warning, args.critical), NoopContext('mem_usage_rate'))
        elif args.sub_status:
            check = nagiosplugin.Check(ProxmoxSubscription(args.host, args.username, args.password, args.node, args.verify_ssl), ProxmoxContext('subscription_status'))
        elif args.updates:
            check = nagiosplugin.Check(
                    ProxmoxUpdates(args.host, args.username, args.password, args.node, args.verify_ssl),
                    ProxmoxUpdatesContext('updates_total'),
                    ProxmoxUpdatesContext('updates_optional'),
                    ProxmoxUpdatesContext('updates_normal'),
                    ProxmoxUpdatesEvalContext('updates_eval'),
                    UpdatesSummary()
			)
        elif args.name:
            _log.debug("VM Name is set to {0}".format(args.vmname))
            check = nagiosplugin.Check(ProxmoxVM(args.host, args.username, args.password, args.node, vmname=args.name, verify_ssl=args.verify_ssl), ProxmoxContext('vm_status'))
        elif args.vmid:
            _log.debug("VMID is set to {0}".format(args.vmid))
            check = nagiosplugin.Check(ProxmoxVM(args.host, args.username, args.password, args.node, vmid=args.vmid, verify_ssl=args.verify_ssl), ProxmoxContext('vm_status'))
        else:
            check = nagiosplugin.Check(Proxmox(args.host, args.username, args.password, args.node, args.verify_ssl), ProxmoxContext('node_status'))
            
        check.main(args.verbose, args.timeout)

                                                                       
    except KeyboardInterrupt:
        print("\nAbbruch durch Benutzer Ctrl+C")
    except KeyError as e:
        print("Key Not Found in Dictionary: ", e)
    except TypeError as e:
        exc_type, exc_obj, exc_tb = sys.exc_info()
        print("Type Error: {0} in line {1}".format(e, exc_tb.tb_lineno))
    except RuntimeError as e:
        print("RuntimeError: ",e)
    except Exception as e:
        exc_type, exc_obj, exc_tb = sys.exc_info()
        fname = os.path.split(exc_tb.tb_frame.f_code.co_filename)[1]
        print("Unexpected error {0}: {1} in {2} line {3}".format(exc_type, e, fname, exc_tb.tb_lineno))
#   finally:
#       print("Finally ended")


if __name__ == '__main__':
    main()