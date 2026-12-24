#!/usr/bin/env python3
"""Eighth disjoint MNB OAM Raiffeisen security table adapter.
Reported mixed transferable-security nominal/value source facts only; no lookthrough.
Section II uses the first trading day AFTER period cutoff. Never infer shares,
trades, underlying fund exposure, class/firm rollups, or cutoff-date holdings.
"""
import argparse, collections, json, re, subprocess, tempfile, time
from decimal import Decimal
from datetime import datetime, timezone
from pathlib import Path
from international_ownership_stage import finalized_bundle, stable_id, VisibleTextParser
from stage_mnb_amundi_h1 import sha, enc, pdf_text, valid_isin
SOURCE='mnb_raiffeisen_h1_fund_securities'
ROOT='https://kozzetetelek.mnb.hu'
RECORD='K430441/2026'
META=ROOT+'/kozzetetelek?viewid='+RECORD
HOME=ROOT+'/en/kezdooldal'
MANAGER='Raiffeisen Befektetési Alapkezelő Zrt.'
REG='11467058'
PUB='2026.08.26. 13:55:44'
LIMIT=4*1024*1024
REPORTS={"934474":{"fund":"Raiffeisen Megoldás Pro Abszolút Hozamú Alap","report_title_name":"Raiffeisen Megoldás Pro Abszolút Hozamú Alap","fund_registry":"1111-74","filename":"Raiffeisen_Megoldas_Pro_Abszolut_Hozamu_Alap_2026H1.pdf","classes":{"A":"HUF","B":"HUF","E":"EUR","Q":"HUF","R":"HUF","U":"USD"},"valuation_currency":"HUF","currency_label":"Ft","cutoff_nav_facts":{"2025.12.31":"19 453 829 943 Ft","2026.06.30":"21 832 356 099 Ft"},"tables":{"2026-07-01":{"printed_date":"2026-07-01","actual_date":"2026-07-01","total":"15401859106","weight":"70.34","rows":["ACCO ABAC HUF HU0000716402 111 710 070 264 184 262 1,21","ACCO PR I HUF HU0000725478 103 327 058 209 605 240 0,96","ACCO SH I HUF HU0000725452 60 596 439 116 507 440 0,53","HOLD COLUM A HUF HU0000705702 79 967 559 365 326 995 1,67","HOLD ORI HUF HUF HU0000720339 40 159 238 114 520 693 0,52","HOLD SUPERPA HUF HU0000713243 67 810 377 121 610 859 0,56","MNB260702 HUF HU0000627195 1 300 000 000 1 300 000 000 5,94","MPROG BOND I HUF HU0000714688 55 335 041 150 169 507 0,69","OTP EMDA HUF HU0000706361 24 102 485 185 960 843 0,85","OTP FKINCS A HUF HU0000707633 42 166 159 168 904 140 0,77","RAFORTE Q HUF HU0000722871 277 921 673 531 568 555 2,43","RAGASZKA I HUF HU0000737200 135 000 000 144 094 815 0,66","RAIA C UJ HUF HU0000707880 581 844 595 1 811 062 869 8,27","RAKA I HUF HU0000718259 294 251 263 440 201 949 2,01","RARA R HUF HU0000719208 337 209 267 1 008 783 104 4,61","RCBINFLSHT EUR AT0000A0JQU5 45 038 1 739 153 089 7,94","RCM ASIA ESG EUR AT0000745872 2 808 444 982 262 2,03","RCM EN EQUIT EUR AT0000688684 4 188 295 248 673 1,35","RCM EUR RESZ EUR AT0000785225 6 243 702 987 443 3,21","RCM FE.EM.LB EUR AT0000A0FXM6 8 988 412 556 966 1,88","RCM FEL B.RV EUR AT0000677927 13 341 1 325 923 570 6,06","RCM GASP EUR AT0000A0SDZ3 16 512 1 321 778 549 6,04","RCM304EUCOVT EUR AT0000607270 661 600 480 912 981 2,20","RCMOESTERAKT EUR AT0000765573 552 700 724 052 467 3,31","RETALON Q HUF HU0000722889 138 274 931 309 242 342 1,41","UBU5 GY EUR IE00B78JSG98 1 486 62 352 276 0,28","URW FP EUR FR0013326246 8 764 318 789 383 1,46","VIG ALFA A HUF HU0000703970 72 904 255 331 377 834 1,51"],"nominals":["111 710 070","103 327 058","60 596 439","79 967 559","40 159 238","67 810 377","1 300 000 000","55 335 041","24 102 485","42 166 159","277 921 673","135 000 000","581 844 595","294 251 263","337 209 267","45 038","2 808","4 188","6 243","8 988","13 341","16 512","661 600","552 700","138 274 931","1 486","8 764","72 904 255"],"class_navs":{"A":"13 274 263 886","B":"18 464 635","E":"16 757 547,59","Q":"37 422 094","R":"129 926 332","U":"7 979 699,31"}}},"iv_rows":["UBU5 GY EUR IE00B78JSG98 1 486 62 352 276 0,28","URW FP EUR FR0013326246 8 764 318 789 383 1,46","ACCO ABAC HUF HU0000716402 111 710 070 264 184 262 1,21","ACCO PR I HUF HU0000725478 103 327 058 209 605 240 0,96","ACCO SH I HUF HU0000725452 60 596 439 116 507 440 0,53","HOLD COLUM A HUF HU0000705702 79 967 559 365 326 995 1,67","HOLD ORI HUF HUF HU0000720339 40 159 238 114 520 693 0,52","HOLD SUPERPA HUF HU0000713243 67 810 377 121 610 859 0,56","MNB260702 HUF HU0000627195 1 300 000 000 1 300 000 000 5,94","MPROG BOND I HUF HU0000714688 55 335 041 150 169 507 0,69","OTP EMDA HUF HU0000706361 24 102 485 185 960 843 0,85","OTP FKINCS A HUF HU0000707633 42 166 159 168 904 140 0,77","RAFORTE Q HUF HU0000722871 277 921 673 531 568 555 2,43","RAGASZKA I HUF HU0000737200 135 000 000 144 094 815 0,66","RAIA C UJ HUF HU0000707880 581 844 595 1 811 062 869 8,27","RAKA I HUF HU0000718259 294 251 263 440 201 949 2,01","RARA R HUF HU0000719208 337 209 267 1 008 783 104 4,61","RCBINFLSHT EUR AT0000A0JQU5 45 038 1 739 153 089 7,94","RCM ASIA ESG EUR AT0000745872 2 808 444 982 262 2,03","RCM EN EQUIT EUR AT0000688684 4 188 295 248 673 1,35","RCM EUR RESZ EUR AT0000785225 6 243 702 987 443 3,21","RCM FE.EM.LB EUR AT0000A0FXM6 8 988 412 556 966 1,88","RCM FEL B.RV EUR AT0000677927 13 341 1 325 923 570 6,06","RCM GASP EUR AT0000A0SDZ3 16 512 1 321 778 549 6,04","RCM304EUCOVT EUR AT0000607270 661 600 480 912 981 2,20","RCMOESTERAKT EUR AT0000765573 552 700 724 052 467 3,31","RETALON Q HUF HU0000722889 138 274 931 309 242 342 1,41","VIG ALFA A HUF HU0000703970 72 904 255 331 377 834 1,51","MNB260702 HUF HU0000627195 1 300 000 000 1 300 000 000 5,94"]},"934475":{"fund":"Raiffeisen Megoldás Start Abszolút Hozamú Alap","report_title_name":"Raiffeisen Megoldás Start Abszolút Hozamú Alap","fund_registry":"1111-236","filename":"Raiffeisen_Megoldas_Start_Abszolut_Hozamu_Alap_2026H1.pdf","classes":{"A":"HUF","B":"HUF","E":"EUR","Q":"HUF","R":"HUF","U":"USD"},"valuation_currency":"HUF","currency_label":"Ft","cutoff_nav_facts":{"2025.12.31":"53 925 133 043 Ft","2026.06.30":"60 483 729 018 Ft"},"tables":{"2026-01-05":{"printed_date":"2026-01-05","actual_date":"2026-01-05","total":"47185819613","weight":"87.51","rows":["2027/A MÁK HUF HU0000403118 2 000 000 000 1 908 018 000 3,54","ACCO ABAC HUF HU0000716402 304 062 012 666 230 579 1,24","ACCO PR I HUF HU0000725478 25 580 141 48 036 333 0,09","ACCO PR I HUF HU0000725478 311 242 576 584 474 964 1,08","ACCO ROMIHUF HUF HU0000718622 207 995 023 865 946 511 1,61","ACCO SH I HUF HU0000725452 148 587 311 268 178 105 0,50","EU 260109 EUR EU000A3L7AT2 21 000 000 8 091 619 452 15,01","EXIM 260121 HUF HU0000364898 1 000 000 000 1 056 675 000 1,96","EXIM 260218 HUF HU0000364971 1 000 000 000 1 051 113 000 1,95","EXIM 260318 HUF HU0000365077 1 000 000 000 1 045 570 000 1,94","HOLD CITAD A HUF HU0000707948 225 623 284 932 890 910 1,73","HOLD COLUM A HUF HU0000705702 215 067 285 947 387 090 1,76","HOLD KE RV HUF HU0000706163 347 547 010 1 482 603 223 2,75","HOLD ORI HUF HUF HU0000720339 112 320 871 294 776 242 0,55","HOLD SUPERPA HUF HU0000713243 120 317 437 235 736 270 0,44","MNB260108 HUF HU0000626924 5 000 000 000 4 998 700 000 9,27","MPROG BOND I HUF HU0000714688 107 666 382 257 504 179 0,48","OTP EMDA HUF HU0000706361 50 475 807 394 554 039 0,73","OTP FKINCS A HUF HU0000707633 70 066 291 228 319 908 0,42","RAFORTE Q HUF HU0000722871 26 622 540 46 204 723 0,09","RAFORTE Q HUF HU0000722871 594 540 752 1 031 854 608 1,91","RAGASZKA I HUF HU0000737200 375 000 000 387 550 500 0,72","RAIA C UJ HUF HU0000707880 54 024 713 177 908 512 0,33","RAIA C UJ HUF HU0000707880 1 513 334 876 4 983 555 513 9,24","RAKA I HUF HU0000718259 3 913 307 454 5 351 365 764 9,92","RARA R HUF HU0000719208 85 066 122 245 003 106 0,45","RARA R HUF HU0000719208 1 470 088 087 4 234 072 734 7,85","RCBINFLSHT EUR AT0000A0JQU5 44 904 1 793 767 066 3,33","RCM EM BOND EUR AT0000636758 1 273 104 162 301 0,19","RCM FE.EM.LB EUR AT0000A0FXM6 6 608 314 825 922 0,58","RCM304EUCOVT EUR AT0000607270 1 013 600 788 783 196 1,46","RETALON Q HUF HU0000722889 357 016 996 768 335 563 1,42","RETALON Q HUF HU0000722889 17 127 004 36 858 991 0,07","UBU5 GY EUR IE00B78JSG98 561 22 844 685 0,04","UETC GT EUR LU1953188833 7 046 26 381 358 0,05","URW FP EUR FR0013326246 19 718 704 912 663 1,31","VIG ALFA A HUF HU0000703970 8 145 124 33 809 669 0,06","VIG ALFA A HUF HU0000703970 186 775 700 775 288 934 1,44"],"nominals":["2 000 000 000","304 062 012","25 580 141","311 242 576","207 995 023","148 587 311","21 000 000","1 000 000 000","1 000 000 000","1 000 000 000","225 623 284","215 067 285","347 547 010","112 320 871","120 317 437","5 000 000 000","107 666 382","50 475 807","70 066 291","26 622 540","594 540 752","375 000 000","54 024 713","1 513 334 876","3 913 307 454","85 066 122","1 470 088 087","44 904","1 273","6 608","1 013 600","357 016 996","17 127 004","561","7 046","19 718","8 145 124","186 775 700"],"class_navs":{"A":"38 341 566 320","B":"50 033 705","E":"27 327 029,89","Q":"38 241 698","R":"15 154","U":"15 096 877,33"}},"2026-07-01":{"printed_date":"2026-07-01","actual_date":"2026-07-01","total":"40866833650","weight":"67.56","rows":["2027/A MÁK HUF HU0000403118 2 000 000 000 1 990 486 000 3,29","2027/B MÁK HUF HU0000404157 2 000 000 000 2 033 606 000 3,36","2032/B MÁK HUF HU0000406087 1 500 000 000 1 512 102 000 2,50","ACCO ABAC HUF HU0000716402 304 062 012 719 079 293 1,19","ACCO PR I HUF HU0000725478 344 963 685 699 779 878 1,16","ACCO PR I HUF HU0000725478 25 580 141 51 890 876 0,09","ACCO ROMIHUF HUF HU0000718622 60 856 406 292 142 577 0,48","ACCO SH I HUF HU0000725452 148 587 311 285 685 554 0,47","EXIM 270120 HUF HU0000366208 2 000 000 000 2 047 906 000 3,39","HOLD COLUM A HUF HU0000705702 228 031 571 1 041 748 550 1,72","HOLD KE RV HUF HU0000706163 186 146 010 872 750 035 1,44","HOLD ORI HUF HUF HU0000720339 112 320 871 320 301 497 0,53","HOLD SUPERPA HUF HU0000713243 120 317 437 215 776 810 0,36","MNB260702 HUF HU0000627195 5 600 000 000 5 600 000 000 9,26","MPROG BOND I HUF HU0000714688 107 666 382 292 187 504 0,48","OTP EMDA HUF HU0000706361 56 786 638 438 132 876 0,72","OTP FKINCS A HUF HU0000707633 70 066 291 280 663 141 0,46","RAFORTE Q HUF HU0000722871 746 774 004 1 428 321 779 2,36","RAFORTE Q HUF HU0000722871 26 622 540 50 919 761 0,08","RAGASZKA I HUF HU0000737200 375 000 000 400 263 375 0,66","RAIA C UJ HUF HU0000707880 54 024 713 168 158 564 0,28","RAIA C UJ HUF HU0000707880 1 513 334 876 4 710 440 942 7,79","RAKA I HUF HU0000718259 3 913 307 454 5 854 335 344 9,68","RARA R HUF HU0000719208 1 493 673 448 4 468 419 715 7,39","RARA R HUF HU0000719208 85 066 122 254 480 748 0,42","RCBINFLSHT EUR AT0000A0JQU5 39 161 1 512 211 335 2,50","RCM FE.EM.LB EUR AT0000A0FXM6 8 582 393 921 215 0,65","RCM304EUCOVT EUR AT0000607270 564 100 410 040 829 0,68","RETALON Q HUF HU0000722889 357 016 996 798 443 877 1,32","RETALON Q HUF HU0000722889 42 866 689 95 868 392 0,16","UBU5 GY EUR IE00B78JSG98 561 23 539 453 0,04","URW FP EUR FR0013326246 19 718 717 239 736 1,19","VIG ALFA A HUF HU0000703970 8 145 124 37 022 716 0,06","VIG ALFA A HUF HU0000703970 186 775 700 848 967 278 1,40"],"nominals":["2 000 000 000","2 000 000 000","1 500 000 000","304 062 012","344 963 685","25 580 141","60 856 406","148 587 311","2 000 000 000","228 031 571","186 146 010","112 320 871","120 317 437","5 600 000 000","107 666 382","56 786 638","70 066 291","746 774 004","26 622 540","375 000 000","54 024 713","1 513 334 876","3 913 307 454","1 493 673 448","85 066 122","39 161","8 582","564 100","357 016 996","42 866 689","561","19 718","8 145 124","186 775 700"],"class_navs":{"A":"41 563 656 637","B":"50 967 744","E":"37 953 264,26","Q":"40 472 594","R":"15 451","U":"17 190 361,28"}}},"iv_rows":["2027/A MÁK HUF HU0000403118 2 000 000 000 1 990 486 000 3,29","2027/B MÁK HUF HU0000404157 2 000 000 000 2 033 606 000 3,36","2032/B MÁK HUF HU0000406087 1 500 000 000 1 512 102 000 2,50","EXIM 270120 HUF HU0000366208 2 000 000 000 2 047 906 000 3,39","UBU5 GY EUR IE00B78JSG98 561 23 539 453 0,04","URW FP EUR FR0013326246 19 718 717 239 736 1,19","ACCO ABAC HUF HU0000716402 304 062 012 719 079 293 1,19","ACCO PR I HUF HU0000725478 370 543 826 751 670 754 1,24","ACCO ROMIHUF HUF HU0000718622 60 856 406 292 142 577 0,48","ACCO SH I HUF HU0000725452 148 587 311 285 685 554 0,47","HOLD COLUM A HUF HU0000705702 228 031 571 1 041 748 550 1,72","HOLD KE RV HUF HU0000706163 186 146 010 872 750 035 1,44","HOLD ORI HUF HUF HU0000720339 112 320 871 320 301 497 0,53","HOLD SUPERPA HUF HU0000713243 120 317 437 215 776 810 0,36","MNB260702 HUF HU0000627195 5 600 000 000 5 600 000 000 9,26","MPROG BOND I HUF HU0000714688 107 666 382 292 187 504 0,48","OTP EMDA HUF HU0000706361 56 786 638 438 132 876 0,72","OTP FKINCS A HUF HU0000707633 70 066 291 280 663 141 0,46","RAFORTE Q HUF HU0000722871 773 396 544 1 479 241 540 2,45","RAGASZKA I HUF HU0000737200 375 000 000 400 263 375 0,66","RAIA C UJ HUF HU0000707880 1 567 359 589 4 878 599 506 8,07","RAKA I HUF HU0000718259 3 913 307 454 5 854 335 344 9,68","RARA R HUF HU0000719208 1 578 739 570 4 722 900 463 7,81","RCBINFLSHT EUR AT0000A0JQU5 39 161 1 512 211 335 2,50","RCM FE.EM.LB EUR AT0000A0FXM6 8 582 393 921 215 0,65","RCM304EUCOVT EUR AT0000607270 564 100 410 040 829 0,68","RETALON Q HUF HU0000722889 399 883 685 894 312 269 1,48","VIG ALFA A HUF HU0000703970 194 920 824 885 989 994 1,46","2027/A MÁK HUF HU0000403118 2 000 000 000 1 990 486 000 3,29","2027/B MÁK HUF HU0000404157 2 000 000 000 2 033 606 000 3,36","2032/B MÁK HUF HU0000406087 1 500 000 000 1 512 102 000 2,50","EXIM 270120 HUF HU0000366208 2 000 000 000 2 047 906 000 3,39","MNB260702 HUF HU0000627195 5 600 000 000 5 600 000 000 9,26"]}}
def url(a):return ROOT+'/downloadkozzetetel?did='+RECORD+'&id='+a
def get(u):
 if u not in {META,*map(url,REPORTS)}:raise ValueError('URL not allowlisted')
 with tempfile.TemporaryDirectory() as td:
  p=Path(td)/'source'
  q=subprocess.run(['curl','--silent','--show-error','--max-time','40','--max-filesize',str(LIMIT),'--retry','1','--retry-delay','2','--retry-max-time','60','--write-out','%{http_code}','--output',str(p),u],capture_output=True,text=True,timeout=100)
  if q.returncode or q.stdout.strip()!='200':raise ValueError('source request failed '+q.stdout.strip())
  b=p.read_bytes()
  if not 0<len(b)<=LIMIT:raise ValueError('source missing/oversized')
  return b,datetime.now(timezone.utc).isoformat()
def compact(t):return ' '.join(t.replace('\u00a0',' ').replace('\u202f',' ').split())
def parse_meta(raw):
 s=raw.decode('utf-8','strict');p=VisibleTextParser();p.feed(s);f=compact(' '.join(p.values))
 if not all(x in f for x in (RECORD,REG,'Raiffeisen','2026 féléves jelentések','Eredeti',PUB)):raise ValueError('metadata identity or original/publication mismatch')
 for a,r in REPORTS.items():
  if a not in s or r['filename'] not in f:raise ValueError('attachment mismatch '+a)
 names=set(re.findall(r'Raiffeisen_[^\s<>]+_2026H1\.pdf',f))
 if len(names)!=17:raise ValueError('catalogue report denominator mismatch '+str(len(names)))
 return PUB
def number(s):return Decimal(s.replace(' ','').replace(',','.'))
def canon(n):return format(n,'f')
ID=r'[A-Z]{2}[A-Z0-9]{9}[0-9]'
AMT=r'[0-9]+(?: [0-9]{3})*(?:,[0-9]+)?'
ROW=re.compile(r'^\s*(.+?)\s+([A-Z]{3})\s+('+ID+r')\s+('+AMT+r')\s{2,}('+AMT+r')\s{2,}([0-9]+,[0-9]+)\s*$')
def parse_table(table,spec):
 rows=[];observed=[]
 for line in table.splitlines():
  if not re.search(r'\b'+ID+r'\b',line):continue
  m=ROW.fullmatch(line)
  if not m:raise ValueError('unrecognized numeric layout '+compact(line)[:180])
  name,ccy,isin,n,v,w=m.groups()
  observed.append(compact(line))
  rows.append(dict(reported_security_name=compact(name),reported_isin=isin,isin_checksum_valid=valid_isin(isin),reported_instrument_currency=ccy,reported_nominal_amount=canon(number(n)),reported_value_amount=canon(number(v)),reported_portfolio_weight_pct=canon(number(w))))
 if [x['reported_nominal_amount'] for x in rows]!=[canon(number(x)) for x in spec['nominals']]:raise ValueError('independent nominal split mismatch')
 if observed!=spec['rows']:raise ValueError('independent indexed row comparison mismatch '+str(len(rows))+' expected '+str(len(spec['rows'])))
 total=sum(Decimal(x['reported_value_amount']) for x in rows)
 if abs(total-Decimal(spec['total']))>len(rows):raise ValueError('security total mismatch')
 return rows,canon(total)
def parse_text(a,txt):
 r=REPORTS[a];txt=txt.replace('\u00a0',' ').replace('\u202f',' ');flat=compact(txt)
 if not all(x in flat for x in (r['fund'],r['report_title_name'],r['fund_registry'],MANAGER,'2026.06.30','FORDULÓNAPOT KÖVETŐ ELSŐ KERESKEDÉSI NAPON')):raise ValueError('identity or dates/next trading day basis mismatch')
 for date,fact in r['cutoff_nav_facts'].items():
  if not any(date in compact(line) and fact in compact(line) for line in txt.splitlines()):raise ValueError('cutoff NAV identity missing '+date)
 iv=re.split(r'IV\.\s+A befektetési alap összetétele',txt,maxsplit=1)[1]
 iv=re.split(r'V\.\s+',iv,maxsplit=1)[0]
 if not re.search(r'Nagyságrend:\s*'+re.escape(r['currency_label'])+r'\b',iv):raise ValueError('explicit Section IV denomination absent')
 section=re.split(r'II\.\s+Vagyonkimutatás',txt,maxsplit=1)[1]
 section,iii=re.split(r'III\.\s+A forgalomban',section,maxsplit=1)
 iii=re.split(r'IV\.\s+A befektetési alap összetétele',iii,maxsplit=1)[0]
 heading=r'BEFEKTETÉSI\s+ALAP\s+NETTÓ\s+ESZKÖZÉRTÉKE\s+FORDULÓNAPOT\s+KÖVETŐ\s+ELSŐ\s+KERESKEDÉSI\s+NAPON\*?'
 scopes=re.split(heading,section)[1:]
 if len(scopes)!=2:raise ValueError('exact two Section II headings required')
 tables={};series_tables={k:[] for k in r['classes']};unselected=[]
 for key,scoped in zip(('2026-01-05','2026-07-01'),scopes):
  literal=key.replace('-','.')
  if not re.match(r'\s*'+re.escape(literal)+r'\.?(?:\s|$)',scoped):raise ValueError('table printed date changed '+key)
  if key not in r['tables']:
   if a!='934474' or re.search(r'\b'+ID+r'\b',scoped):raise ValueError('unexpected source text rows in unselected raster table')
   unselected.append(dict(printed_date=key,actual_date=key,coverage_state='raster_security_table_visible_in_official_pdf_independent_visual_review_not_text_extracted',source_positions_staged=0,denominator=None))
   continue
  spec=r['tables'][key]
  part=re.split(r'Banki egyenlegek',scoped,maxsplit=1)[0]
  if not all(x in part for x in ('ISIN','Névérték','Eszköz érték')):raise ValueError('table headers missing')
  totalfmt=f"{int(spec['total']):,}".replace(',',' ')
  if totalfmt+' '+spec['weight'].replace('.',',') not in compact(part):raise ValueError('reported securities subtotal/weight missing')
  rows,total=parse_table(part,spec)
  for row in rows:
   row['reported_security_kind']='reported_transferable_security_nominal_type_unresolved_not_shares'
  cut=compact(scoped)
  for k,v in r['classes'].items():
   label=(r['fund']+'a' if a=='934474' and k=='Q' else r['fund'])+' '+k+' sorozat'
   nv=spec['class_navs'][k]
   if not re.search(re.escape(label)+r'\s+Nettó eszközérték\s+'+re.escape(nv)+r'\s+'+v+r'\b',cut):raise ValueError('dated class NAV missing '+k+' '+key)
   series_tables[k].append(dict(table_key=key,printed_date=key,verified_as_of_date=key,reported_class_label=label,reported_class_nav=nv,reported_nav_currency=v))
  tables[key]=dict(rows=rows,printed_date=key,portfolio_as_of_date=key,reported_date_basis='first_trading_day_after_cutoff',reported_subtotal=spec['total'],reported_weight_pct=spec['weight'],computed_value_sum=total,rounding_residual_reported_subtotal_less_source_rows=canon(Decimal(spec['total'])-Decimal(total)))
 classes=[dict(reported_series=k,reported_currency=v,reported_isin=None,reported_table_refs=series_tables[k],reported_table_dates=[x['verified_as_of_date'] for x in series_tables[k]]) for k,v in r['classes'].items()]
 # Section IV has source-reported aggregates of distinct July lots and repeated debt classification.
 # Verify the source lines against the independent official index; compare exact nominal/value per
 # ISIN to grouped Section II (no sum of repeated Section IV classification lines).
 ivraw=[line for line in iv.splitlines() if re.search(r'\b'+ID+r'\b',line)]
 if [compact(x) for x in ivraw]!=r['iv_rows']:raise ValueError('Section IV independently indexed row mismatch')
 iv_by={};section2=collections.defaultdict(lambda:[Decimal(0),Decimal(0),0])
 for row in tables['2026-07-01']['rows']:
  k=(row['reported_isin'],row['reported_instrument_currency'])
  vals=section2[k];vals[0]+=Decimal(row['reported_nominal_amount']);vals[1]+=Decimal(row['reported_value_amount']);vals[2]+=1
 for line in ivraw:
  m=ROW.fullmatch(line)
  if not m:raise ValueError('unknown Section IV numeric layout '+compact(line))
  _,ccy,isin,n,v,w=m.groups();k=(isin,ccy);pair=(number(n),number(v))
  if k in iv_by and iv_by[k]!=pair:raise ValueError('conflicting Section IV repeat')
  iv_by[k]=pair
 if set(iv_by)!=set(section2):raise ValueError('Section II/IV security set differs')
 residuals=[]
 for k,(n,v,c) in section2.items():
  ni,vi=iv_by[k]
  if abs(n-ni)>c or abs(v-vi)>c:raise ValueError('Section IV group totals differ '+str(k))
  if n!=ni or v!=vi:residuals.append(dict(isin=k[0],instrument_currency=k[1],nominal_residual=canon(ni-n),value_residual=canon(vi-v)))
 class_note='A/B/E/Q/R/U source unit classes; same portfolio, separate reported NAV currencies. No class/firm rollup or lookthrough.'
 if a=='934474':class_note+=' Q July source label typos Alapa preserved. Jan5 raster visible in official PDF; no text rows independently verified, remains unselected.'
 if a=='934475':class_note+=' Section II duplicate lots retained separately, Section IV aggregates and repeats are crosschecks only, not additional observations.'
 return dict(reported_fund_name=r['fund'],reported_fund_title_name=r['report_title_name'],reported_fund_registry_id=r['fund_registry'],reported_manager_name=MANAGER,reported_manager_registry_id=REG,reported_unit_share_classes=classes,reported_fund_valuation_currency=r['valuation_currency'],reported_section_iv_currency_label=r['currency_label'],reported_section_i_aggregate_nav_currency=r['valuation_currency'],valuation_currency_evidence='Section IV denomination and Section I cutoff NAV corroborate HUF; not native instrument currency.',reported_cutoff_nav_facts=r['cutoff_nav_facts'],reported_date_conflict=None,reported_class_label_note=class_note,section_iv_repeated_line_count=len(ivraw),section_iv_distinct_line_count=len(iv_by),section_iv_aggregate_residuals=residuals,unselected_source_tables=unselected,tables=tables,source_report_period_end='2026-06-30',reported_date_basis='per_section_ii_table_date; unselected raster held separately',source_document_publication_date='2026-08-26')
def parsed(a,meta,pdf,at):
 return dict(**parse_text(a,pdf_text(pdf)),source_record_id=RECORD+':'+a,attachment_id=a,source_url=META,attachment_url=url(a),publication_display_local=parse_meta(meta),publication_display_timezone=None,document_origin='Eredeti',raw_pdf_sha256=sha(pdf),raw_pdf_bytes=len(pdf),raw_metadata_sha256=sha(meta),raw_metadata_bytes=len(meta),retrieved_at=at,source_vintage_available_from=at,source_payload_kind='transformed_redacted_factual_extract')
def stage(f,root):
 payload=enc(f);key=f['source_record_id'];sid=stable_id('source',SOURCE,key,f['raw_pdf_sha256'],f['raw_metadata_sha256']);fund=stable_id('reported-fund',SOURCE,f['reported_fund_registry_id']);manager=stable_id('reported-manager',SOURCE,REG)
 cov='complete_reported_section_ii_transferable_security_lines_only_not_cutoff_shares_or_lookthrough'
 dates=sorted(f['tables']); common=dict(source_document_id=sid,source=SOURCE,source_document_publication_date=f['source_document_publication_date'],original_public_filing_date=None,latest_position_specific_amendment_date=None,source_vintage_available_from=f['source_vintage_available_from'],frequency='semiannual',coverage_type=cov)
 doc=dict(**common,jurisdiction='HU',source_url=META,attachment_url=f['attachment_url'],source_record_id=key,source_sha256=sha(payload),raw_source_sha256=f['raw_pdf_sha256'],raw_source_bytes=f['raw_pdf_bytes'],raw_metadata_sha256=f['raw_metadata_sha256'],raw_metadata_bytes=f['raw_metadata_bytes'],source_payload_kind=f['source_payload_kind'],attribution='Raiffeisen fund original report via Magyar Nemzeti Bank OAM; transformed factual extraction',license_url=HOME,license_status='conditional factual extraction; accuracy and transformation disclosure; no framing or raw redistribution',source_frequency='semiannual',portfolio_as_of_date=None,reported_portfolio_dates=sorted({t['portfolio_as_of_date'] for t in f['tables'].values() if t['portfolio_as_of_date']}),reported_source_table_dates=[dict(table_key=k,printed_date=f['tables'][k]['printed_date'],actual_date=f['tables'][k]['portfolio_as_of_date']) for k in dates],reported_date_conflict=f['reported_date_conflict'],reported_class_label_note=f['reported_class_label_note'],section_iv_repeated_line_count=f['section_iv_repeated_line_count'],section_iv_distinct_line_count=f['section_iv_distinct_line_count'],section_iv_aggregate_residuals=f['section_iv_aggregate_residuals'],unselected_source_tables=f['unselected_source_tables'],source_report_period_end=f['source_report_period_end'],reported_date_basis=f['reported_date_basis'],source_document_publication_display=f['publication_display_local'],source_document_publication_display_timezone=None,source_document_origin=f['document_origin'],retrieved_at=f['retrieved_at'],source_security_row_denominator=sum(len(t['rows']) for t in f['tables'].values()),valuation_currency_evidence=f['valuation_currency_evidence'],reported_section_iv_currency_label=f['reported_section_iv_currency_label'],reported_section_i_aggregate_nav_currency=f['reported_section_i_aggregate_nav_currency'],reported_cutoff_nav_facts=f['reported_cutoff_nav_facts'],valuation_currency=f['reported_fund_valuation_currency'])
 ents=[dict(entity_id=fund,reported_name=f['reported_fund_name'],reported_fund_registry_id=f['reported_fund_registry_id'],entity_type='fund_portfolio_not_share_class',reported_report_title_name=f['reported_fund_title_name'],source_document_id=sid,reported_manager_id=manager,reported_unit_share_classes=f['reported_unit_share_classes'],canonical_entity_id=None,ultimate_parent_id=None),dict(entity_id=manager,reported_name=MANAGER,reported_manager_registry_id=REG,entity_type='reported_fund_manager_not_owner',source_document_id=sid,canonical_entity_id=None,ultimate_parent_id=None)]
 secs=[];pos=[];hold=[];counts={}
 for date in dates:
  tab=f['tables'][date];duplicates=collections.Counter(x['reported_isin'] for x in tab['rows']);counts[date]=dict(rows=len(tab['rows']),duplicate_groups=sum(v>1 for v in duplicates.values()),duplicate_lines=sum(v for v in duplicates.values() if v>1),printed_date=tab['printed_date'],portfolio_as_of_date=tab['portfolio_as_of_date'],reported_subtotal=tab['reported_subtotal'],computed_value_sum=tab['computed_value_sum'],rounding_residual=tab['rounding_residual_reported_subtotal_less_source_rows'],valuation_currency=f['reported_fund_valuation_currency'])
  for i,row in enumerate(tab['rows'],1):
   sec=stable_id('reported-isin',row['reported_isin']) if row['isin_checksum_valid'] else stable_id('unresolved-reported-security',sid,date,str(i))
   secs.append(dict(security_id=sec,reported_name=row['reported_security_name'],reported_isin=row['reported_isin'],isin_checksum_valid=row['isin_checksum_valid'],source_document_id=sid,canonical_security_id=None))
   pid=stable_id('position-observation',sid,fund,date,str(i));duplicate=duplicates[row['reported_isin']]>1
   pos.append(dict(**common,position_id=pid,source_record_id=f'{key}:{date}:{i}',holder_observation_id=fund,holder_type='fund',reported_fund_name=f['reported_fund_name'],reported_manager_id=manager,security_id=sec,**row,portfolio_as_of_date=tab['portfolio_as_of_date'],source_table_key=date,reported_portfolio_date_display=tab['printed_date'],source_report_period_end=f['source_report_period_end'],reported_date_basis=tab['reported_date_basis'],trade_date=None,shares=None,native_currency=row['reported_instrument_currency'],valuation_currency=f['reported_fund_valuation_currency'],market_value=None,ownership_percentage=None,ownership_denominator_shares=None,ultimate_parent_id=None,aggregation_eligibility='withheld_duplicate_nominal_value_fund_level_no_rollup_or_lookthrough',source_duplicate_isin=duplicate))
   if tab['portfolio_as_of_date'] is None:reason='source_portfolio_as_of_date_conflict_no_temporal_assignment'
   elif not row['isin_checksum_valid']:reason='source_isin_checksum_failed'
   elif duplicate:reason='duplicate_reported_isin_distinct_source_lines_no_additive_rollup'
   elif row['reported_security_kind']=='reported_fund_unit':reason='reported_fund_unit_no_lookthrough_no_rollup'
   else:reason='reported_transferable_security_nominal_type_unresolved_not_shares_no_parent_no_lookthrough'
   hold.append(dict(source_document_id=sid,position_id=pid,reason=reason))
 b=finalized_bundle(root,SOURCE,payload,'.json',doc,pos,ents,secs,hold,f['retrieved_at']);m=json.loads((b/'manifest.json').read_text())
 for name,raw in {'source.json':payload,'source_documents.jsonl':enc(doc),'positions.jsonl':b''.join(map(enc,pos)),'entities.jsonl':b''.join(map(enc,ents)),'securities.jsonl':b''.join(map(enc,secs)),'quarantine.jsonl':b''.join(map(enc,hold))}.items():
  if (b/name).read_bytes()!=raw or m['files'][name]['sha256']!=sha(raw):raise ValueError('immutable stage mismatch')
 return dict(source_record_id=key,attachment_id=f['attachment_id'],bundle=str(b.relative_to(root)),manifest_sha256=sha((b/'manifest.json').read_bytes()),counts=m['counts'],date_counts=counts,raw_pdf_sha256=f['raw_pdf_sha256'],raw_pdf_bytes=f['raw_pdf_bytes'],raw_metadata_sha256=f['raw_metadata_sha256'],raw_metadata_bytes=f['raw_metadata_bytes'])
def batch(root):
 root.mkdir(parents=True,exist_ok=True);p=root/'receipt.json'
 if p.exists():
  receipt=json.loads(p.read_text())
  for s in receipt['staged']:
   f=json.loads((root/'staged'/s['bundle']/'source.json').read_text())
   if stage(f,root/'staged')!=s:raise ValueError('offline replay mismatch')
  return receipt
 r=dict(source=SOURCE,selected_documents=2,catalogue_report_links=17,selected_table_denominator=3,source_requests=0,maximum_network_attempts=6,canonical_eligible=0,canonical_merge_performed=False,raw_payload_redistributed=False,market_denominator=None,license_url=HOME,staged=[],failed=[]);start=time.monotonic();meta=None
 try:
  r['source_requests']+=1;meta,_=get(META);r.update(raw_metadata_sha256=sha(meta),raw_metadata_bytes=len(meta));parse_meta(meta)
 except Exception as e:r['failed'].append(dict(source='metadata',error=type(e).__name__+': '+str(e)[:240]));meta=None
 if meta is not None:
  for a in REPORTS:
   digests={}
   try:
    time.sleep(1);r['source_requests']+=1;pdf,at=get(url(a));digests=dict(raw_pdf_sha256=sha(pdf),raw_pdf_bytes=len(pdf))
    try:
     f=parsed(a,meta,pdf,at)
    except Exception:
     # Bounded layout diagnostics, factual security lines/dated class and denomination markers only.
     txt=pdf_text(pdf);facts=[]
     for line in txt.splitlines():
      if re.search(r'\b'+ID+r'\b',line) or re.search(r'202[56]\.\d{2}\.\d{2}|Nagyságrend:|\b[A-Z]{1,2} sorozat\b|^\s*Nettó eszközérték\s+\d|FORDULÓNAPOT KÖVETŐ|Átruházható értékpapírok|Portfolió összesített nettó eszközértéke',line):
       facts.append(line.strip()[:220])
     (root/f'diagnostic_{a}.json').write_bytes(enc(dict(kind='bounded_factual_security_layout_diagnostic',raw_pdf_sha256=digests['raw_pdf_sha256'],raw_pdf_bytes=digests['raw_pdf_bytes'],raw_metadata_sha256=sha(meta),raw_metadata_bytes=len(meta),retrieved_at=at,lines=facts[:280])))
     raise
    r['staged'].append(stage(f,root/'staged'))
   except Exception as e:r['failed'].append(dict(attachment_id=a,error=type(e).__name__+': '+str(e)[:240],**digests))
   r['elapsed_seconds']=round(time.monotonic()-start,3);p.write_bytes(enc(r))
 r['elapsed_seconds']=round(time.monotonic()-start,3);p.write_bytes(enc(r));return r
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();r=batch(a.output);print(json.dumps(r,ensure_ascii=False,indent=2));raise SystemExit(2 if r['failed'] or len(r['staged'])!=2 else 0)
