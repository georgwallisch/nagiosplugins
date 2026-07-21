#!/usr/bin/perl -w

#
# $Id: check_snmp_optime.pl / Version 1.0 / 2026-07-21 / gw@phpco.de
#
# Copyright (C) 2024-2026 Georg Wallisch
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU General Public License
# as published by the Free Software Foundation; either version 2
# of the License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program; if not, write to the Free Software
# Foundation, Inc., 59 Temple Place - Suite 330, Boston, MA  02111-1307, USA.
#
# Report bugs to:  gw@phpco.de
#
#
# CHANGELOG:
#
# 0.1 - xx.xx.2024 - First testing version
# 1.0 - 21.07.2026 - First productive version:
#      * angepasst an aktuelle Net::SNMP API
#      * use strict aktiviert
#      * Code vereinfacht
#      * diverse Bugfixes
#

$ENV{'PATH'}='';
$ENV{'BASH_ENV'}='';
$ENV{'ENV'}='';

use POSIX;
use warnings;
use strict;

use Monitoring::Plugin qw(%ERRORS);
use Math::Round qw(nearest);
use Net::SNMP;

# Constructor of core monitoring object
my $np = Monitoring::Plugin->new(
	usage => "Usage: %s -H <host> -o <OID> [-C <community>] [-P <snmp_version>] [-t <timeout>] [ -c|--critical=<threshold> ] [ -w|--warning=<threshold> ]",
	version => '1.0',
	blurb => 'This plugin checks a snmp values which represents a time period as a string and converts it to a comparable integer value',
	);

# add options
$np->add_arg(
	spec => 'hostname|H=s',
	help => 'Hostname to query - (required). ',
	required => 1,
	);
$np->add_arg(
	spec => 'community|C=s',
	help => 'SNMP read community (default=public). ',
	default => 'public',
	);
$np->add_arg(
	spec => 'snmp_version|P=s',
	help => 'SNMP Protocol Version v1 (default) or v2c',
	default => 'v1',
	);
$np->add_arg(
	spec => 'port_number|p=i',
	help => 'SNMP Port (default=161)',
	default => 161,
	);
$np->add_arg(
	spec => 'oid|o=s',
	help => 'OID to read its value',
	required => 1
	);
$np->add_arg(
	spec => 'warning|w=s',
	help => 'Warning Threshold. See https://www.monitoring-plugins.org/doc/guidelines.html#THRESHOLDFORMAT for the threshold format. ',
	);
$np->add_arg(
	spec => 'critical|c=s',
	help => 'Critical Threshold. See https://www.monitoring-plugins.org/doc/guidelines.html#THRESHOLDFORMAT for the threshold format. ',
	);

# Parse and process arguments
$np->getopts;

my $host = $np->opts->hostname;
my $oid = $np->opts->oid;
my $community = $np->opts->community;
my $port = $np->opts->port_number;
my $snmpver = lc($np->opts->snmp_version);
my $timeout = $np->opts->timeout;

if ($snmpver =~ /^(?:1|v1|snmpv1)$/) {
    $snmpver = 1;
}
elsif ($snmpver =~ /^(?:2|2c|v2c|snmpv2c)$/) {
    $snmpver = 2;
}
elsif ($snmpver =~ /^(?:3|v3|snmpv3)$/) {
    $np->plugin_die("SNMPv3 is currently not supported by this plugin.");
}
else {
    $np->plugin_die("Unknown SNMP version '".$np->opts->snmp_version."'.");
}

$SIG{ALRM} = sub {
    $np->plugin_die("Plugin timed out after ${timeout}s");
};

alarm($timeout);

# ------------------------------------------------------
# Start here with Main Program
# ------------------------------------------------------

my ($session, $error) = Net::SNMP->session(	
   -hostname    => $host,
   -community   => $community,
   -port 		=> $port,
   -version     => $snmpver,
   );

if(!defined $session) {
	$np->plugin_die("ERROR initializing SNMP session: $error !");
}

printf "USING SNMP VERSION:\t$snmpver\nUSING COMMUNITY:\t$community\nUSING PORT:\t\t$port\nTIMEOUT SET TO:\t\t$timeout s\nGETTING OID:\t\t$oid\n" if ($np->opts->verbose);

my $uom = 's';
my $code = $ERRORS{'UNKNOWN'};
my $label = "operation_time";

my $result = $session->get_request(-varbindlist => [ $oid ]);

if(!defined $result) {
	$error = $session->error();
	$np->plugin_die("ERROR getting OID ($oid): $error !");
}

my $value = $result->{$oid};

$session->close();

printf "RESULT:\t\t$value\n" if ($np->opts->verbose);

unless ($value =~ /(M|D|:)/) {
    $np->plugin_die("OID does not contain a valid operation time string: '$value'");
}
	
my $months = 0;
my $days = 0;
my $hours = 0;
my $minutes = 0;
my $seconds = 0;

if($value =~ m/(\d+)M/) {
	$months = $1;
}

if($value =~ m/(\d+)D/) {
	$days = $1;
}

if($value =~ m/(\d+):(\d{2}):(\d{2})/) {
	$hours = $1;
	$minutes = $2;
	$seconds = $3;
}
my $fmin = 60;
my $fhour = 60 * $fmin;
my $fday = 24 * $fhour;
# LANCOM months are approximated with 31 days
my $fmonth = 31 * $fday;

my $period = $months * $fmonth + $fday * $days + $fhour * $hours + $fmin * $minutes + $seconds;

$code = $np->check_threshold($period);

# Writing Performance-Data
$np->add_perfdata(
	label => $label,
	value => $period,
	uom => $uom,
	warning  => $np->opts->warning,
    critical => $np->opts->critical
);

$np->plugin_exit(
        return_code => $code,
        message     => $label." = ".$period.$uom." (".$value.")"
  );

alarm(0);

exit $ERRORS{'OK'}
# ------------------------------------------------------
# End Main Program
# ------------------------------------------------------