# check_proxmox

A Nagios / Icinga monitoring plugin for [Proxmox VE](https://www.proxmox.com/en/proxmox-virtual-environment), written in Python. It talks to the Proxmox API and works with Icinga 2, Icinga 1, Nagios and anything else that runs Nagios-compatible plugins.

**Status:** beta (version 0.4)

## Features

- Node online status
- Memory usage of a node, as percentage or as absolute value (selectable base unit)
- Status of a Proxmox service (e.g. `pveproxy`, `pvedaemon`)
- Status of a single VM **or LXC container**, selected by name or ID
- Inventory check: compares the guests on a node with a list of expected guests (missing guest = CRITICAL, unknown guest = WARNING)
- Subscription status
- Pending apt updates
- Authentication with an **API token** (recommended) or with user and password
- Nagios-compliant exit codes and performance data
- Diagnostic modes to list nodes, guests and services (useful for setup)

## Requirements

- Python 3.6 or newer
- Python modules [`proxmoxer`](https://pypi.org/project/proxmoxer/) and [`nagiosplugin`](https://pypi.org/project/nagiosplugin/) (`requests` and `urllib3` come with proxmoxer)

On Debian/Ubuntu:

```bash
sudo apt install python3-proxmoxer python3-nagiosplugin python3-requests
```

If the packages are not available, use a virtual environment (current Debian releases do not allow system-wide `pip install`):

```bash
python3 -m venv /opt/check_proxmox-venv
/opt/check_proxmox-venv/bin/pip install proxmoxer nagiosplugin requests
```

Then change the first line (shebang) of the plugin to `#!/opt/check_proxmox-venv/bin/python3`.

## Installation

```bash
git clone https://github.com/georgwallisch/nagiosplugins.git
sudo install -D -m 0755 nagiosplugins/check_proxmox.py /usr/local/lib/nagios/plugins/check_proxmox.py
```

Adjust the target directory to your plugin directory. The user that runs the checks (`nagios` on Debian, `icinga` on Red Hat based systems) must be able to execute the file.

## Setting up Proxmox VE

Do not use `root@pam` for monitoring. Create a dedicated user, a role with the required privileges and an API token on **each** Proxmox host. The steps below use the web interface (*Datacenter → Permissions*). The equivalent shell commands are listed at the end of this section.

### 1. Create a user

*Datacenter → Permissions → Users → Add*

- **User name:** `monitoring`
- **Realm:** `Proxmox VE authentication server`
- **Password:** none. The user never logs in, only its API token is used.

The full user ID is `monitoring@pve`.

### 2. Create a role

*Datacenter → Permissions → Roles → Create*

- **Name:** `monitor`
- **Privileges:** `Sys.Audit`, `Datastore.Audit`, `Sys.Modify`, `VM.Audit`

`Sys.Modify` is only needed for the updates check (listing the available updates). It allows changes to the system settings of the node, so leave it out if you do not use that check.

### 3. Create an API token

*Datacenter → Permissions → API Tokens → Add*

- **User:** `monitoring@pve`
- **Token ID:** `icinga` (any name)
- **Privilege Separation:** keep it enabled (default)

The secret is shown **only once**. Copy it right away into your monitoring configuration (see [Token secrets in a separate file](#2-token-secrets-in-a-separate-file)).

### 4. Assign the permissions

*Datacenter → Permissions → Add*, once as *User Permission* and once as *API Token Permission*:

| Type | Path | User / API Token | Role | Propagate |
|---|---|---|---|---|
| User Permission | `/` | `monitoring@pve` | `monitor` | yes |
| API Token Permission | `/` | `monitoring@pve!icinga` | `monitor` | yes |

**Both permissions are required.** With privilege separation, the effective rights of a token are the intersection of the rights of the user and of the token. If only one of the two is set, requests fail with `Permission check failed`.

Alternatively, disable *Privilege Separation* when creating the token. Then the token inherits the rights of the user and only the user permission is needed. Privilege separation has the advantage that a token can be restricted further than its user.

### The same on the shell

```bash
pveum user add monitoring@pve --comment "Monitoring"
pveum role add monitor --privs "Sys.Audit Datastore.Audit Sys.Modify VM.Audit"
pveum user token add monitoring@pve icinga      # prints the secret, only once!
pveum acl modify / --users monitoring@pve --roles monitor
pveum acl modify / --tokens 'monitoring@pve!icinga' --roles monitor
```

### Test

Test it from the command line, ideally as the user that runs your checks:

```bash
export PVE_TOKEN_VALUE='xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx'
./check_proxmox.py -H 192.0.2.10 -u monitoring@pve -T icinga --list-nodes
```

`--list-nodes` shows the node name that you need for the `-N` option.

## Usage

```
check_proxmox.py -H HOST [-N NODE] [-u USER] (-T TOKENID [-X SECRET] | -p PASSWORD)
                 [check option] [-w RANGE] [-c RANGE] [-t SECONDS] [-S] [-v]
```

### Options

| Option | Description |
|---|---|
| `-H`, `--host` | Proxmox host name or IP address (required). Port 8006 is used. |
| `-N`, `--node` | Node name as shown in Proxmox, e.g. `pve`. Required for all checks. |
| `-u`, `--username` | User name including realm. Default: `root@pam`. For tokens e.g. `monitoring@pve`. |
| `-T`, `--token-name` | API token name, the part after the `!` (e.g. `icinga`). Enables token authentication. |
| `-X`, `--token-value` | API token secret. Prefer the environment variable `PVE_TOKEN_VALUE`. |
| `-p`, `--password` | Password. Prefer the environment variable `PVE_PASSWORD`. |
| `-m`, `--mem-usage` | Memory usage of the node in percent |
| `-M`, `--mem-usage-total` | Memory usage of the node as absolute value |
| `-B`, `--mem-base-unit` | Unit for absolute memory values: `B`, `KiB`, `MiB`, `GiB`, `TiB`, `KB`, `MB`, `GB`, `TB`. Default: `B` |
| `-w`, `--warning` | Warning threshold (Nagios range) |
| `-c`, `--critical` | Critical threshold (Nagios range) |
| `-s`, `--service` | Status of the given Proxmox service, e.g. `pveproxy` |
| `-n`, `--name` | Status of the VM or container with this name |
| `-i`, `--vmid` | Status of the VM or container with this ID |
| `-e`, `--expect-vms` | Inventory check. Comma-separated list of the expected VM and container names |
| `-b`, `--sub-status` | Subscription status |
| `--allow-no-subscription` | Treat status 'notfound' (no subscription) as OK |
| `-a`, `--updates` | Pending apt updates |
| `-t`, `--timeout` | Timeout in seconds. Default: 10 |
| `-S`, `--verify-ssl` | Verify the TLS certificate. Off by default because Proxmox uses a self-signed certificate out of the box. |
| `-v`, `--verbose` | Verbosity, up to four times. `-vvv` additionally prints a traceback on errors, `-vvvv` enables debug logging. |
| `--list-nodes` | List all nodes of the host |
| `--list-guests` | List all guest (virtual machines or container) on node |
| `--list-vms` | List all QEMU virtual machines on node |
| `--list-lxc` | List all LXC containers on node |
| `--list-services` | List all services of the node |
| `-V`, `--version` | Print the version |

Only one check is run per call. If several check options are given, the first one in this order is used: `-s`, `-m`, `-M`, `-b`, `-a`, `-e`, `-n`, `-i`. Without any of these, the node status is checked.

### Examples

```bash
export PVE_TOKEN_VALUE='xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx'
PVE="./check_proxmox.py -H 192.0.2.10 -N pve -u monitoring@pve -T icinga"

$PVE                           # node is online
$PVE -m -w 85 -c 95            # memory usage in percent
$PVE -M -B GiB -w 28 -c 30     # used memory in GiB
$PVE -s pveproxy               # service is running
$PVE -n freepbx                # VM or container by name
$PVE -i 100                    # VM or container by ID
$PVE -e freepbx,3cx            # inventory: expected guests
$PVE -b                        # subscription
$PVE -a                        # pending updates
$PVE --list-guests             # diagnostics
```

### Check results

| Check | OK | WARNING | CRITICAL | UNKNOWN |
|---|---|---|---|---|
| Node | online | | offline | node not found |
| Service (`-s`) | running | | not running | service not found |
| VM / container (`-n`, `-i`) | running | | stopped | other status (e.g. paused) or not found |
| Memory (`-m`, `-M`) | within thresholds | above `-w` | above `-c` | no data |
| Subscription (`-b`) | active | any other status | | no data |
| Updates (`-a`) | no updates | only optional updates | other updates pending | no data |
| Inventory (`-e`) | all expected guests present, no others | unknown guest found | expected guest missing | |

Notes:

- Thresholds use the [Nagios range format](https://nagios-plugins.org/doc/guidelines.html#THRESHOLDFORMAT): `-w 85` alerts when the value is above 85, `-w 10:20` alerts when it is outside of 10 to 20. With `-M`, thresholds are in the unit selected with `-B`.
- **Updates:** "optional" refers to the Debian package priority (`optional`) and not to the urgency of an update. Most packages have this priority, so CRITICAL is the exception. The result reflects the apt cache of the node (the last `apt update`).
- **Units:** Nagios only defines `B`, `KB`, `MB`, `GB` and `TB` for performance data. The binary units (`KiB`, `MiB`, `GiB`, `TiB`) are supported by the plugin, but some graphing tools may not understand them. In that case use the decimal units.
- **Inventory:** guests are compared by name (by ID if a guest has no name). The names are the ones shown by `--list-vms`.

### Performance data

- Memory: `ram_pct` (with warning/critical thresholds, 0 to 100 %), `ram_used`, `ram_max`
- Updates: `updates_total`, `updates_optional`, `updates_normal`
- Inventory: `vm_count`, `vm_missing`, `vm_unexpected`

### Exit codes

The plugin follows the Nagios plugin guidelines: `0` OK, `1` WARNING, `2` CRITICAL, `3` UNKNOWN. Errors (wrong arguments, connection or authentication problems, missing permissions) are reported as a single line `UNKNOWN: <message>` with exit code 3. The `--list-*` options only print diagnostic output and also exit with code 3 (UNKNOWN), so that they never look like a successful check by accident.

## Icinga 2 configuration

The examples use these file names. Adjust them to your setup:

| File | Content |
|---|---|
| `/etc/icinga2/constants.conf` | plugin directory |
| `/etc/icinga2/secrets.conf` | API token secrets |
| `/etc/icinga2/conf.d/proxmox.conf` | command, services and hosts |

### 1. Plugin directory

In `constants.conf`, if you do not already have a constant for your own plugins:

```
const MyPluginDir = "/usr/local/lib/nagios/plugins"
```

### 2. Token secrets in a separate file

Keep the secrets out of the host definitions, so that these can be shared or put under version control. Create `/etc/icinga2/secrets.conf` with one constant per Proxmox host:

```
/* Proxmox API token secrets */
const PveTokenPve1 = "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"
const PveTokenPve2 = "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"
```

Make sure that only root and the Icinga user can read the file (the group is `nagios` on Debian/Ubuntu and `icinga` on Red Hat based systems):

```bash
chown root:nagios /etc/icinga2/secrets.conf
chmod 640 /etc/icinga2/secrets.conf
```

Include it in `/etc/icinga2/icinga2.conf` directly below `constants.conf`. The constants must be known before the host objects are read:

```
include "constants.conf"
include "secrets.conf"
```

If your checks are executed on satellites or agents, the file has to exist on every node that compiles the configuration that uses the constants. It is not synchronized with the zone configuration.

### 3. CheckCommand

```
object CheckCommand "check_proxmox" {
  command = [ MyPluginDir + "/check_proxmox.py" ]

  // The token secret is passed in the environment, not on the command line
  // (where it would be visible in the process list)
  env = {
    "PVE_TOKEN_VALUE" = "$proxmox_token_pw$"
  }

  // Defaults, can be overridden per host or service
  vars.proxmox_user       = "monitoring@pve"
  vars.proxmox_token_name = "icinga"
  vars.proxmox_token_pw   = ""

  arguments = {
    "-H" = "$address$"
    "-N" = "$proxmox_nodename$"
    "-u" = "$proxmox_user$"
    "-T" = "$proxmox_token_name$"
    "-n" = "$vm_name$"
    "-i" = "$vmid$"
    "-s" = "$proxmox_service$"
    "-e" = "$proxmox_expect_vms$"
    "-B" = "$proxmox_mem_unit$"
    "-t" = "$proxmox_timeout$"
    "-w" = "$proxmox_warn$"
    "-c" = "$proxmox_crit$"
    "--mem-usage" = {
      set_if = "$proxmox_memusage$"
    }
    "--mem-usage-total" = {
      set_if = "$proxmox_memusage_total$"
    }
    "--updates" = {
      set_if = "$proxmox_updates$"
    }
    "--sub-status" = {
      set_if = "$proxmox_substatus$"
    }
    "--verify-ssl" = {
      set_if = "$proxmox_verify_ssl$"
    }    
    "--allow-no-subscription" = {
      set_if = "$proxmox_nosub_ok$"
    }
  }
}
```

### 4. Services

```
// Node is online
apply Service "pve_status" {
  import "generic-service"
  check_command = "check_proxmox"
  assign where host.vars.proxmox_nodename
}

// Memory usage in percent
apply Service "pve_memory" {
  import "generic-service"
  check_command = "check_proxmox"
  vars.proxmox_memusage = true
  vars.proxmox_warn = 85
  vars.proxmox_crit = 95
  assign where host.vars.proxmox_nodename
}

// Pending updates, no need to check this often
apply Service "pve_updates" {
  import "generic-service"
  check_command = "check_proxmox"
  vars.proxmox_updates = true
  check_interval = 6h
  assign where host.vars.proxmox_nodename
}

// Subscription status (optional)
apply Service "pve_subscription" {
  import "generic-service"
  check_command = "check_proxmox"
  vars.proxmox_substatus = true
  check_interval = 12h
  assign where host.vars.proxmox_nodename
}

// Inventory: only for hosts that have a list of expected guests
apply Service "pve_inventory" {
  import "generic-service"
  check_command = "check_proxmox"
  assign where host.vars.proxmox_expect_vms
}

// One service per VM or container, defined in host.vars.proxmox_vms
apply Service for (guest => config in host.vars.proxmox_vms) {
  import "generic-service"
  check_command = "check_proxmox"
  vars += config
}
```

### 5. Hosts

```
object Host "pve1" {
  import "generic-host"
  display_name = "Proxmox host 1"
  address = "192.0.2.10"

  vars.proxmox_nodename = "pve1"
  vars.proxmox_token_pw = PveTokenPve1

  // services for single guests: by name or by ID
  vars.proxmox_vms["FreePBX"] = {
    vm_name = "freepbx"
  }
  vars.proxmox_vms["Fileserver"] = {
    vmid = 101
  }

  // expected guests for the inventory check
  vars.proxmox_expect_vms = "freepbx,fileserver"
}
```

Check the configuration and reload Icinga:

```bash
icinga2 daemon -C && systemctl reload icinga2
```

### Notes on the Icinga configuration

- **No `set_if` for text values.** Icinga evaluates `set_if` only as a number or a boolean. A text value such as `"icinga"` or `"freepbx"` does not enable the argument, and the plugin then silently runs without it. The arguments above are therefore plain macros: Icinga omits an argument automatically when its macro is not defined. `set_if` is only used for the on/off switches.
- **Name of the secret variable.** Icinga Web 2 masks custom variables whose names match `*pw*`, `*pass*` or `community` (option `protected_customvars`). That is why the variable is called `proxmox_token_pw`. Keep `pw` or `pass` in the name, otherwise the secret is shown in the web interface. The secret is still a host variable. It can be read via the Icinga API and with `icinga2 object list`, so restrict API users and web interface roles accordingly.
- **Using a password** instead of a token is possible. Pass it in the environment as well (`"PVE_PASSWORD" = "$proxmox_pw$"` in `env`) and add `"-p"` only if you accept that it shows up in the process list.

## Troubleshooting

| Message | Cause |
|---|---|
| `UNKNOWN: Either --token-name (+ token value) or --password is required` | Neither `-T` nor a password reached the plugin. Check the arguments of the CheckCommand (see the note about `set_if`). |
| `UNKNOWN: --token-name requires --token-value or env PVE_TOKEN_VALUE` | The secret did not reach the plugin. Check the `env` block of the CheckCommand and the host variable. |
| `UNKNOWN: No node name ...` | `-N` is missing. Use `--list-nodes`. |
| `401` / `authentication failure` | Wrong user, token name or secret. The user is given with realm (`monitoring@pve`), the token name without it. |
| `Permission check failed` | Missing privileges. The permission must be set for the user **and** for the token (unless privilege separation is off), see *Setting up Proxmox VE*. |
| `VM not found` (UNKNOWN) | Wrong name or ID. Compare with `--list-vms`. The node name (`-N`) must be the node the guest is running on. |
| TLS errors with `-S` | The certificate of the Proxmox host is not trusted by the monitoring server. Do not use `-S` or install a valid certificate. |
| `icinga2 daemon -C` fails | Syntax error in the configuration, often in `secrets.conf` (each line needs `const Name = "value"`). A reload does not take place and Icinga keeps running with the old configuration. |

To see what the plugin does, run it by hand as the user of your monitoring system and use `-vvv` (traceback) or `-vvvv` (debug output). To see the command line that Icinga really runs, enable the debug log with `icinga2 feature enable debuglog` and search `/var/log/icinga2/debug.log` for `check_proxmox`. The token secret is not part of the command line. Disable the debug log again afterwards.

## Security notes

- Use a dedicated monitoring user with the least privileges that are needed, and an API token without a password login.
- Pass secrets in the environment (`PVE_TOKEN_VALUE`, `PVE_PASSWORD`), not as command line options.
- Protect `secrets.conf` with file permissions (`root:nagios`, mode 640).
- Certificate verification is off by default. On untrusted networks use a valid certificate and `-S`.

## Limitations

- One node per call. The node must be given with `-N`.
- The plugin connects to the standard API port 8006.
- One check per call.
- The state of a guest is only evaluated for `running` and `stopped`. Everything else (e.g. `paused`) is UNKNOWN.

## Author and license

Georg Wallisch, <gw@phpco.de>

Released under the [MIT License](LICENSE).
