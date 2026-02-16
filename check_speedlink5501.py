#!/usr/bin/python3
# -*- coding: utf-8 -*-

""" This is a monitoring plugin for the ZYXEL SPEEDLINK 5501 Router
"""

__author__ = "Georg Wallisch"
__contact__ = "gw@phpco.de"
__copyright__ = "Copyright © 2025 by Georg Wallisch"
__credits__ = ["Georg Wallisch"]
__date__ = "2025/07/25"
__deprecated__ = False
__email__ =	 "gw@phpco.de"
__license__ = "open source software"
__maintainer__ = "Georg Wallisch"
__status__ = "alpha"
__version__ = "0.1"
__doc__= "Zyxel Speedlink 5501 monitoring plugin"


import argparse
import sys, os
import requests
import nagiosplugin
import logging
from bs4 import BeautifulSoup


logging.basicConfig(stream=sys.stdout) #, encoding='utf-8'
_log = logging.getLogger(__name__)
LOG_LEVELS = ["CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"]

class SpeedlinkSummary(nagiosplugin.Summary):
	def __init__(self):
		#TODO
		self.thought = "Hm.."
	
	def ok(self, results):
		return 'Tja..'

class SpeedlinkContext(nagiosplugin.Context):
	def __init__(self, name, fmt_metric=None, result_cls=nagiosplugin.Result):
		 super().__init__(name, fmt_metric, result_cls)

	def performance(self, metric, ressource):
		return None

	def evaluate(self, metric, resource):
		self.fmt_metric = self.name + ': ' + metric.value
		if metric.value is None:
			_log.debug('Metric value is NONE!')
			return self.result_cls(nagiosplugin.Unknown, None, metric)
		elif self.name == 'DSL Status':
			if metric.value == 'Leitung verbunden':			
				return self.result_cls(nagiosplugin.Ok, None, metric)
			else:
				return self.result_cls(nagiosplugin.Critical, None, metric)
		elif self.name == 'Internet Status':
			if metric.value == 'Verbunden':			
				return self.result_cls(nagiosplugin.Ok, None, metric)
			else:
				return self.result_cls(nagiosplugin.Critical, None, metric)
		elif self.name.startswith('WLAN'):
			if metric.value == 'Aktiviert':			
				return self.result_cls(nagiosplugin.Ok, None, metric)
			else:
				return self.result_cls(nagiosplugin.Warning, None, metric)
		else:
			return self.result_cls(nagiosplugin.Ok, None, metric)

class Speedlink(nagiosplugin.Resource):
	
	def __init__(self, host, username, password, check=None, use_ssl=True, verify_ssl=False):
		
		self.possible_checks = ['DSL', 'Internet', 'WLAN24', 'WLAN50', 'Phone']
		self.checks = self.possible_checks
		self.host = host
		self.username = username
		self.password = password
		self.use_ssl = use_ssl
		self.verify_ssl = verify_ssl
		self.session = requests.Session()
		self.logged_in = False
		self.soup = None
		
		if self.use_ssl:
			self.url = 'https://'
		else:
			self.url = 'http://'
			
		self.url += self.host
								
		_log.debug('Host: %s', self.host)
		_log.debug('User (Pw): %s (%a)', self.username, self.password)
		_log.debug('use_ssl is set to %s', self.use_ssl)
		_log.debug('verify_ssl is set to %s', self.verify_ssl)
		
		if isinstance(check, str):
			_log.debug('Just check %s', check)
			self.checks = [check]
		elif isinstance(check, list):
			if len(check) > 0:
				_log.debug('Got a List of Checks: %s', check)
				self.checks = []
				for e in check:
					if e in self.possible_checks:
						self.checks.add(e)			

		
	def cook(self):
		login_data = None
	
		if not self.logged_in:		
			login_data = {'LoginName': self.username, 'LoginPass': self.password}
	
		response = self.session.post(self.url + '/webng.cgi', data=login_data, verify=self.verify_ssl)
				
		if response.status_code != 200:			
			_log.info('Error on Request! Got Status code %i', response.status_code)
			return False
			
		_log.debug('Got Status Code 200 from request!')
		#print(response.text)
		soup = BeautifulSoup(response.text, 'html.parser')
		
		#msg = soup.find('p', id='message')
		if soup.find(string='Falsche Anmeldedaten'):
			_log.info('Error on Login! Bad credentials!')		
			return False
			
		msg = soup.find('p', class_="SasLogin_login_0")			
			
		if msg:
			if msg.get_text().find('gesperrt'):
				_log.info('Error on Login: %s', msg.get_text()) 
				return False
				
		_log.info('Successfully logged in!')
		self.logged_in = True
		self.soup = soup
		
	def getDataFromSoup(self, flavour):
		
		n = 1
		
		if flavour == 'DSL':
			tableid = 'StgTable_dsl_2'
		elif flavour == 'Internet':
			tableid = 'StgTable_internet_2'
		elif flavour == 'WLAN24':
			tableid = 'StgTable_wlan24_2'
		elif flavour == 'WLAN50':
			tableid = 'StgTable_wlan50_2'
		elif flavour == 'Phone':
			tableid = 'StgTable_phone_2'
			#n = 2
		else:
			return False
		
		dish = self.soup.find('table', id=tableid)
		
		garnish = {}
				
		if dish:
			_log.info('Checking %s Status..', flavour)
			rows = dish.find_all('tr')
			
			if not rows:
				_log.debug('No rows found! %s', str(dish))
			else:
				r = 0
				for row in rows:
					r += 1
					cols = row.find_all('td')
					if not cols:
						_log.debug('No cols found in Row %i', r)
					else:						
						cols = [ele.text.strip() for ele in cols]
						cols[0] = cols[0].strip() 
						if cols[0] == 'DSL':
							cols[0] = 'Status'
										
						cols[n] = cols[n].replace(u'\xa0', u' ').strip() 
						_log.debug("{0} {1}: {2}".format(flavour, cols[0], cols[n]))
						garnish[cols[0]] = cols[n]
						
				_log.debug('Number of Rows: %i', r)		
		else:
			_log.info('No %s info found!', flavour)
			return False
		
		return garnish
		
	def tasteSoup(self, flavour):
		
		_log.debug('Checking %s Status', flavour)
		status = None

		if self.soup is None:
			self.cook()
		
		if self.soup is None:
			_log.info('Error: No soup left over from request!')
			return [nagiosplugin.Metric('speedlink_status', None)]
			
		taste = self.getDataFromSoup(flavour)
		
		if taste:
			_log.debug(flavour+': %s', str(taste))
			status = taste['Status']		
			
		return nagiosplugin.Metric('{0} Status'.format(flavour), status)
		
			
	def probe(self):
		for e in self.checks:
			yield self.tasteSoup(e)


@nagiosplugin.guarded
def main():
	try:
		argp = argparse.ArgumentParser(description=__doc__)
		
		argp.add_argument('-H', '--host', metavar='ADDRESS', required=True, help='Speedlink host name or IP Address')		
		argp.add_argument('-u', '--username', metavar='USER', default='admin', help='Speedlink user name (default: admin)')
		argp.add_argument('-p', '--password', metavar='PASSWD', required=True, help='User\'s password')
		argp.add_argument('-d', '--dsl', action='store_true', help='Check DSL Status')
		argp.add_argument('-i', '--internet', action='store_true', help='Check Internet Connection Status')
		argp.add_argument('-24', '--wlan24', action='store_true', help='Check WLAN 2.4 Ghz Status')
		argp.add_argument('-50', '--wlan50', action='store_true', help='Check WLAN 5.0 Ghz Status')
		argp.add_argument('-w', '--warning', metavar='RANGE', default='', help='Return warning if value is outside RANGE')
		argp.add_argument('-c', '--critical', metavar='RANGE', default='', help='return critical if value is outside RANGE')
		argp.add_argument('-t', '--timeout', metavar='SECONDS', default='10', help='Seconds before connection times out (default: 10)')
		argp.add_argument('-S', '--verify-ssl', action='store_true', help='Only use if you have set up valid SSL certificates')
		argp.add_argument('-v', '--verbose', action='count', default=0, help='increase output verbosity (use up to 3 times)')
		
		args = argp.parse_args()
		
		loglevel = min(args.verbose, len(LOG_LEVELS)-1)
		_log.setLevel(LOG_LEVELS[loglevel])
				
		_log.debug("Verbosity is set to {0}".format(args.verbose))
		_log.info("Log Level is set to {0} ({1})".format(loglevel, LOG_LEVELS[loglevel]))
		_log.info("Timeout is set to {0}".format(args.timeout))
		
		checklist = []
		
		if args.dsl:
			checklist.append('DSL')
						
		if args.internet:
			checklist.append('Internet')
			
		if args.wlan24:
			checklist.append('WLAN24')
			
		if args.wlan50:
			checklist.append('WLAN50 Status')
			
		_log.debug("Checklist: {0}".format(checklist))
			
		check = nagiosplugin.Check(Speedlink(args.host, args.username, args.password, checklist))
		for e in checklist:
			_log.debug('Adding Context: {0} Status'.format(e))
			check.add(SpeedlinkContext('{0} Status'.format(e)))
		
		check.main(args.verbose, args.timeout)

																	   
	except KeyboardInterrupt:
		print("\nAbbruch durch Benutzer Ctrl+C")
	except TypeError as e:
		exc_type, exc_obj, exc_tb = sys.exc_info()
		print("Type Error: {0} in line {1}".format(e, exc_tb.tb_lineno))
	except RuntimeError as e:
		print("RuntimeError: ",e)
	except Exception as e:
		exc_type, exc_obj, exc_tb = sys.exc_info()
		fname = os.path.split(exc_tb.tb_frame.f_code.co_filename)[1]
		print("Unexpected error {0}: {1} in {2} line {3}".format(exc_type, e, fname, exc_tb.tb_lineno))
#	finally:
#		print("Finally ended")


if __name__ == '__main__':
	main()