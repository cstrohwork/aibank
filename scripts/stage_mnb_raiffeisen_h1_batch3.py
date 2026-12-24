#!/usr/bin/env python3
"""Third disjoint MNB OAM Raiffeisen mixed transferable-security table adapter.
Per-fund valuation currency, actual source dates, class dates and cross-fund overlap holds.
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
REPORTS={
 '934466':dict(fund='Raiffeisen Forte Származtatott Alap',report_title_name='Raiffeisen Forte Abszolút Hozamú Alap',fund_registry='1111-168',filename='Raiffeisen_Forte_Abszolut_Hozamu_Alap_2026H1.pdf',classes={'A':'HUF','E':'EUR','Q':'HUF','R':'HUF','U':'USD'},valuation_currency='HUF',currency_label='Ft',cutoff_nav_facts={'2025.12.31.':'37 015 104 854','2026.06.30.':'56 328 507 761'},tables={'2026-01-05':dict(total='33760116606',weight='91.22',rows=["2020 NO NOK BMG9156K1018 156 159 738 107 063 1,99","6954 JP JPY JP3802400006 64 200 818 955 924 2,21","ACCO ROMIHUF HUF HU0000718622 7 944 901 33 077 038 0,09","ACCO ROMIHUF HUF HU0000718622 71 266 159 296 702 685 0,80","ACCO SP I HUF HU0000722608 112 274 638 295 155 764 0,80","ACCO SP I HUF HU0000722608 9 826 859 25 833 564 0,07","ADOBE USD US00724F1012 6 500 747 134 153 2,02","ALSTOM2 EUR FR0010220475 115 000 1 115 559 570 3,01","APPLE USD US0378331005 3 302 294 816 630 0,80","AT AND T INC USD US00206R1023 119 000 970 796 383 2,62","BBCP US USD US2067041085 163 000 359 202 807 0,97","BC IT EUR IT0004764699 13 000 493 103 884 1,33","BIGGEORGE 34 HUF HU0000737713 191 413 300 211 346 614 0,57","BIGGEORGE19C HUF HU0000737697 67 514 700 158 193 008 0,43","BIGGEORGE20C HUF HU0000737705 89 196 600 105 461 992 0,28","BNK FP EUR LU1834983477 17 552 404 154 254 1,09","BP AMMOCO GBP GB0007980591 405 000 773 580 877 2,09","CCJ US USD CA13321L1085 20 000 600 942 916 1,62","CORDIA261107 HUF HU0000359211 133 333 344 129 634 544 0,35","CTP NA EUR NL00150006R6 160 000 1 100 085 760 2,97","CTP NA EUR NL00150006R6 4 062 27 928 427 0,08","DHT US USD MHY2065G1219 141 000 565 411 156 1,53","DLB US USD US25659T1079 20 000 421 822 648 1,14","ER ST 290131 EUR AT0000A39UM6 400 000 166 745 160 0,45","ESSITYB SS SEK SE0009922164 106 000 1 001 602 056 2,71","EU 260109 EUR EU000A3L7AT2 9 000 000 3 467 836 908 9,37","FLOW EUR BMG3602E1084 78 000 755 137 344 2,04","GBX US USD US3936571013 41 000 629 364 383 1,70","GNK US USD MHY2685T1313 104 000 629 489 182 1,70","IBKR US USD US45841N1072 33 500 707 543 122 1,91","IDTP US USD IE00B1FZSC47 10 000 840 919 410 2,27","INPST EU EUR LU2290522684 125 000 504 392 250 1,36","MFB202910/1 HUF HU0000361035 400 000 000 374 996 000 1,01","MFBEU270629 EUR HU0000362934 1 250 000 513 290 173 1,39","MNB260108 HUF HU0000626924 3 300 000 000 3 299 142 000 8,91","MRVL US USD US5738741041 27 000 753 546 553 2,04","MSM US USD US5535301064 24 000 662 882 928 1,79","MT NA EUR LU1598757687 70 384 1 060 355 090 2,87","MT NA EUR LU1598757687 456 6 869 770 0,02","MVMEN 281003 HUF HU0000365770 150 000 000 151 929 450 0,41","NN NA EUR NL0010773842 29 000 734 749 684 1,99","NOKIAN TYRES EUR FI0009005318 250 000 911 952 750 2,46","NOVAKR280403 EUR XS2793675534 100 000 40 870 437 0,11","ONTO US USD US6833441057 12 000 622 132 574 1,68","OTP 271005 EUR XS2698603326 600 000 240 780 500 0,65","OTP 280520 EUR XS3050686321 200 000 79 352 704 0,21","OTP 280612 EUR XS2838495542 1 157 000 468 081 905 1,26","OTP 301016 EUR XS2917468618 769 000 307 045 571 0,83","POLA360825 PLN PL0000117024 3 500 000 315 641 909 0,85","RAIFF280630 HUF XS2496319810 150 000 000 161 720 250 0,44","RAIFF300523 EUR XS2822443656 1 400 000 581 925 712 1,57","RBI 280915 EUR XS2682093526 500 000 206 021 544 0,56","RBI 290821 EUR XS2765027193 200 000 81 374 127 0,22","SBLK US USD MHY8162K2046 120 000 757 467 888 2,05","SSABA SS SEK SE0000171100 345 000 866 364 828 2,34","URW FP EUR FR0013326246 21 000 750 743 784 2,03","WINGHOLD27/I EUR HU0000363734 1 000 000 420 840 999 1,14"]),'2026-07-01':dict(total='43480538026',weight='76.77',rows=["6954 JP JPY JP3802400006 64 200 906 465 063 1,60","ACCO ROMIHUF HUF HU0000718622 76 257 790 366 077 275 0,65","ACCO ROMIHUF HUF HU0000718622 7 944 901 38 139 680 0,07","ACCO SP I HUF HU0000722608 112 274 638 314 703 902 0,56","ACCO SP I HUF HU0000722608 9 826 859 27 544 519 0,05","ADOBE USD US00724F1012 19 134 1 222 400 124 2,16","AIXTRON AG EUR DE000A0WMPJ6 49 000 915 453 819 1,62","ALSTOM2 EUR FR0010220475 310 000 1 674 646 583 2,96","AMAT US USD US0382221051 10 000 2 252 940 300 3,98","APPLE USD US0378331005 8 000 721 339 757 1,27","BC IT EUR IT0004764699 24 300 712 649 259 1,26","BIGGEORGE 34 HUF HU0000737713 191 413 300 222 381 170 0,39","BIGGEORGE19C HUF HU0000737697 67 514 700 166 642 852 0,29","BIGGEORGE20C HUF HU0000737705 89 196 600 111 190 553 0,20","BNK FP EUR LU1834983477 23 000 565 750 872 1,00","BP AMMOCO GBP GB0007980591 825 394 1 589 549 203 2,81","CCJ US USD CA13321L1085 53 000 1 682 251 514 2,97","CORDIA261107 HUF HU0000359211 66 666 680 66 109 747 0,12","CTP NA EUR NL00150006R6 4 062 23 017 721 0,04","CTP NA EUR NL00150006R6 258 697 1 465 931 903 2,59","DHT US USD MHY2065G1219 242 000 1 246 521 019 2,20","DLB US USD US25659T1079 44 900 735 661 976 1,30","ER ST 290131 EUR AT0000A39UM6 400 000 147 939 110 0,26","FLOW EUR BMG3602E1084 78 000 715 056 498 1,26","GBX US USD US3936571013 26 000 397 072 159 0,70","GNK US USD MHY2685T1313 143 000 1 104 202 499 1,95","IBKR US USD US45841N1072 58 000 1 573 106 995 2,78","IDTP US USD IE00B1FZSC47 11 000 887 776 890 1,57","INFINEON TEC EUR DE0006231004 18 200 527 744 190 0,93","INPST EU EUR LU2290522684 125 000 683 915 063 1,21","INV GY EUR IT0005090300 300 000 656 132 400 1,16","MFB202910/1 HUF HU0000361035 400 000 000 401 302 800 0,71","MFB203002/1 HUF HU0000366323 400 000 000 421 993 600 0,75","MFBEU270629 EUR HU0000362934 1 250 000 453 492 494 0,80","MFBEU290628 EUR HU0000366422 375 000 132 550 330 0,23","MFBEU300327 EUR HU0000366398 500 000 177 268 831 0,31","MICRON TECHN USD US5951121038 130 467 594 799 0,83","MNB260702 HUF HU0000627195 5 000 000 000 5 000 000 000 8,83","MT NA EUR LU1598757687 30 000 561 334 050 0,99","MVMEN 281003 HUF HU0000365770 150 000 000 160 580 700 0,28","NN NA EUR NL0010773842 41 500 1 129 552 520 1,99","NOKIA A EUR FI0009000681 200 000 820 520 550 1,45","NOKIAN TYRES EUR FI0009005318 333 000 1 415 232 851 2,50","NOVAKR280403 EUR XS2793675534 100 000 36 333 048 0,06","OTP 271005 EUR XS2698603326 600 000 224 382 369 0,40","OTP 280520 EUR XS3050686321 200 000 71 377 619 0,13","OTP 280612 EUR XS2838495542 1 157 000 417 609 135 0,74","OTP 301016 EUR XS2917468618 769 000 286 294 958 0,51","OTP 320203 EUR XS3281761901 1 000 000 357 719 621 0,63","POLA360825 PLN PL0000117024 3 500 000 298 601 270 0,53","RAIFF280630 HUF XS2496319810 150 000 000 154 213 350 0,27","RAIFF300523 EUR XS2822443656 1 400 000 518 152 230 0,91","RBI 280915 EUR XS2682093526 500 000 191 742 445 0,34","RBI 290821 EUR XS2765027193 200 000 75 773 209 0,13","SBLK US USD MHY8162K2046 146 102 1 136 805 300 2,01","SSABA SS SEK SE0000171100 280 000 805 648 816 1,42","SYNOPSYS USD US8716071076 5 500 764 499 300 1,35","URW FP EUR FR0013326246 30 000 1 091 246 175 1,93","VZ US USD US92343V1044 105 000 1 385 324 577 2,45","WINGHOLD27/I EUR HU0000363734 1 000 000 369 140 869 0,65","WINGHOLD29/I EUR HU0000366281 1 207 000 433 935 595 0,77"])}),
 '934473':dict(fund='Raiffeisen Megoldás Plusz Abszolút Hozamú Alap',report_title_name='Raiffeisen Megoldás Plusz Abszolút Hozamú Alap',fund_registry='1111-237',filename='Raiffeisen_Megoldas_Plusz_Abszolut_Hozamu_Alap_2026H1.pdf',classes={'A':'HUF','E':'EUR','EQ':'EUR','Q':'HUF','R':'HUF','U':'USD'},valuation_currency='EUR',currency_label='EUR',cutoff_nav_facts={'2025.12.31.':'99 320 631 €','2026.06.30.':'114 897 906 €'},tables={'2026-01-05':dict(total='90883037',weight='91.40',rows=["ACCO ABAC HUF HU0000716402 224 349 219 1 275 629 1,28","ACCO PR I HUF HU0000725478 210 040 059 1 023 544 1,03","ACCO ROMIHUF HUF HU0000718622 151 350 799 1 635 160 1,64","ACCO SH I HUF HU0000725452 115 825 860 542 481 0,55","EU 260109 EUR EU000A3L7AT2 25 000 000 24 994 500 25,14","EXIM 260218 HUF HU0000364971 500 000 000 1 363 819 1,37","HOLD CITAD A HUF HU0000707948 160 657 120 1 723 790 1,73","HOLD COLUM A HUF HU0000705702 156 266 174 1 786 304 1,80","HOLD KE RV HUF HU0000706163 283 813 178 3 141 820 3,16","HOLD ORI HUF HUF HU0000720339 74 242 320 505 616 0,51","HOLD SUPERPA HUF HU0000713243 90 378 682 459 517 0,46","MNB260108 HUF HU0000626924 3 000 000 000 7 782 976 7,83","MPROG BOND I HUF HU0000714688 80 868 443 501 904 0,50","OTP EMDA HUF HU0000706361 23 994 451 486 711 0,49","OTP FKINCS A HUF HU0000707633 50 906 001 430 468 0,43","RAFORTE Q HUF HU0000722871 331 406 490 1 492 572 1,50","RAGASZKA I HUF HU0000737200 275 000 000 737 509 0,74","RAIA C UJ HUF HU0000707880 1 132 314 834 9 676 289 9,73","RAKA I HUF HU0000718259 1 438 044 391 5 103 056 5,13","RARA R HUF HU0000719208 1 005 512 694 7 515 188 7,56","RARA R HUF HU0000719208 94 256 089 704 469 0,71","RCBINFLSHT EUR AT0000A0JQU5 70 782 7 336 554 7,38","RCM EM BOND EUR AT0000636758 2 045 434 174 0,44","RCM FE.EM.LB EUR AT0000A0FXM6 12 186 1 506 433 1,52","RCM304EUCOVT EUR AT0000607270 1 709 000 3 450 813 3,47","RETALON Q HUF HU0000722889 317 159 054 1 771 236 1,78","UBU5 GY EUR IE00B78JSG98 1 740 183 848 0,18","UETC GT EUR LU1953188833 20 155 195 806 0,20","URW FP EUR FR0013326246 17 235 1 598 719 1,61","VIG ALFA A HUF HU0000703970 141 309 675 1 522 133 1,53"]),'2026-07-01':dict(total='72691094',weight='63.21',rows=["2032/B MÁK HUF HU0000406087 1 500 000 000 4 259 591 3,70","ACCO ABAC HUF HU0000716402 224 349 219 1 494 604 1,30","ACCO PR I HUF HU0000725478 210 040 059 1 200 265 1,04","ACCO ROMIHUF HUF HU0000718622 25 555 941 345 595 0,30","ACCO SH I HUF HU0000725452 115 825 860 627 334 0,55","HOLD COLUM A HUF HU0000705702 156 266 174 2 011 036 1,75","HOLD KE RV HUF HU0000706163 132 921 121 1 755 565 1,53","HOLD ORI HUF HUF HU0000720339 74 242 320 596 399 0,52","HOLD SUPERPA HUF HU0000713243 90 378 682 456 593 0,40","MNB260702 HUF HU0000627195 3 800 000 000 10 704 600 9,31","MPROG BOND I HUF HU0000714688 80 868 443 618 226 0,54","OTP EMDA HUF HU0000706361 23 994 451 521 504 0,45","OTP FKINCS A HUF HU0000707633 50 906 001 574 423 0,50","RAFORTE Q HUF HU0000722871 548 048 304 2 952 858 2,57","RAGASZKA I HUF HU0000737200 275 000 000 826 864 0,72","RAIA C UJ HUF HU0000707880 1 132 314 834 9 928 430 8,63","RAKA I HUF HU0000718259 2 057 612 899 8 671 299 7,54","RARA R HUF HU0000719208 94 256 089 794 318 0,69","RARA R HUF HU0000719208 1 005 512 694 8 473 693 7,37","RCBINFLSHT EUR AT0000A0JQU5 61 710 6 711 580 5,84","RCM FE.EM.LB EUR AT0000A0FXM6 12 186 1 575 406 1,37","RCM304EUCOVT EUR AT0000607270 885 100 1 812 065 1,58","RETALON Q HUF HU0000722889 317 159 054 1 998 110 1,74","UBU5 GY EUR IE00B78JSG98 1 740 205 633 0,18","URW FP EUR FR0013326246 17 235 1 765 726 1,54","VIG ALFA A HUF HU0000703970 141 309 675 1 809 378 1,57"])})
}
FORTE_Q_CANDIDATE=dict(reported_isin='HU0000722871',reported_series='Q',related_reported_fund_registry_id='1111-168',related_reported_fund_name='Raiffeisen Forte Származtatott Alap',current_report_title_name='Raiffeisen Forte Abszolút Hozamú Alap',source_identity_evidence_url='https://kozzetetelek.mnb.hu/downloadkozzetetel?did=K89866%2F2024&id=789528#page=1',source_identity_evidence_scope='independently indexed original 2024 KID identifies Q series and exact ISIN; H1 2026 report identifies both names and Q series but not class ISIN. Historical source match candidate only; effective validity and canonical identity unverified.',canonical_entity_id=None,lookthrough_exposure=None)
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
 if observed!=spec['rows']:raise ValueError('independent indexed row comparison mismatch '+str(len(rows))+' expected '+str(len(spec['rows'])))
 total=sum(Decimal(x['reported_value_amount']) for x in rows)
 if abs(total-Decimal(spec['total']))>len(rows):raise ValueError('security total mismatch')
 return rows,canon(total)
def parse_text(a,txt):
 r=REPORTS[a];txt=txt.replace('\u00a0',' ').replace('\u202f',' ');flat=compact(txt)
 if not all(x in flat for x in (r['fund'],r['report_title_name'],r['fund_registry'],MANAGER,'2026.06.30','FORDULÓNAPOT KÖVETŐ ELSŐ KERESKEDÉSI NAPON')):raise ValueError('identity or dates/next trading day basis mismatch')
 for date,fact in r['cutoff_nav_facts'].items():
  if not any(date in compact(line) and fact in compact(line) for line in txt.splitlines()):raise ValueError('cutoff NAV source identity missing '+date)
 iv=re.split(r'IV\.\s+A befektetési alap összetétele',txt,maxsplit=1)[1]
 iv=re.split(r'V\.\s+',iv,maxsplit=1)[0]
 if not re.search(r'Nagyságrend:\s*'+re.escape(r['currency_label'])+r'\b',iv):raise ValueError('explicit Section IV denomination absent')
 section=re.split(r'II\.\s+Vagyonkimutatás',txt,maxsplit=1)[1]
 section=re.split(r'III\.\s+A forgalomban',section,maxsplit=1)[0]
 tables={};series_dates={k:[] for k in r['classes']}
 dates=list(r['tables'])
 for j,(date,spec) in enumerate(r['tables'].items()):
  literal=date.replace('-','.')+'.'
  scoped=section.split(literal,1)[1]
  if j+1<len(dates):scoped=scoped.split(dates[j+1].replace('-','.')+'.',1)[0]
  part=re.split(r'Banki egyenlegek',scoped,maxsplit=1)[0]
  if not all(x in part for x in ('ISIN','Névérték','Eszköz érték')):raise ValueError('table headers missing')
  totalfmt=f"{int(spec['total']):,}".replace(',',' ')
  if totalfmt not in compact(part):raise ValueError('reported securities subtotal missing')
  rows,total=parse_table(part,spec)
  for row in rows:
   if row['reported_isin']==FORTE_Q_CANDIDATE['reported_isin'] and a=='934473':
    if row['reported_security_name']!='RAFORTE Q' or row['reported_instrument_currency']!='HUF':raise ValueError('cross-fund candidate source row mismatch')
    row.update(reported_cross_fund_unit_class_candidate=FORTE_Q_CANDIDATE,reported_security_kind='historically_identified_fund_unit_candidate_no_canonical_mapping')
   else:row['reported_security_kind']='mixed_transferable_security_type_not_independently_resolved'
  # Check actual class headings in each table tail, not an assumed class portfolio.
  cut=compact(scoped)
  for k,v in r['classes'].items():
   m=re.search(r'\b'+re.escape(k)+r' sorozat\s+Nettó eszközérték\s+[\d ,]+\s+'+v+r'\b',cut)
   if m:series_dates[k].append(date)
   elif not(a=='934473' and k=='EQ' and date=='2026-01-05'):raise ValueError('dated source class/currency missing '+k+' '+date)
  tables[date]=dict(rows=rows,reported_subtotal=spec['total'],reported_weight_pct=spec['weight'],computed_value_sum=total,rounding_residual_reported_subtotal_less_source_rows=canon(Decimal(spec['total'])-Decimal(total)))
 if a=='934473':
  if series_dates['EQ']!=['2026-07-01'] or '2026. május 26-án' not in flat:raise ValueError('new EQ class launch/date mismatch')
 classes=[dict(reported_series=k,reported_currency=v,reported_isin=None,reported_table_dates=series_dates[k],**({'source_reported_launch_date':'2026-05-26'} if a=='934473' and k=='EQ' else {}),**({'historical_source_class_candidate':FORTE_Q_CANDIDATE} if a=='934466' and k=='Q' else {})) for k,v in r['classes'].items()]
 return dict(reported_fund_name=r['fund'],reported_fund_title_name=r['report_title_name'],reported_fund_registry_id=r['fund_registry'],reported_manager_name=MANAGER,reported_manager_registry_id=REG,reported_unit_share_classes=classes,reported_fund_valuation_currency=r['valuation_currency'],valuation_currency_evidence='Section IV named currency corroborates portfolio value denomination; Section I reported cutoff NAV facts source context, no cutoff holdings inferred.',reported_cutoff_nav_facts=r['cutoff_nav_facts'],tables=tables,source_report_period_end='2026-06-30',reported_date_basis='first_trading_day_after_cutoff',source_document_publication_date='2026-08-26')
def parsed(a,meta,pdf,at):
 return dict(**parse_text(a,pdf_text(pdf)),source_record_id=RECORD+':'+a,attachment_id=a,source_url=META,attachment_url=url(a),publication_display_local=parse_meta(meta),publication_display_timezone=None,document_origin='Eredeti',raw_pdf_sha256=sha(pdf),raw_pdf_bytes=len(pdf),raw_metadata_sha256=sha(meta),raw_metadata_bytes=len(meta),retrieved_at=at,source_vintage_available_from=at,source_payload_kind='transformed_redacted_factual_extract')
def stage(f,root):
 payload=enc(f);key=f['source_record_id'];sid=stable_id('source',SOURCE,key,f['raw_pdf_sha256'],f['raw_metadata_sha256']);fund=stable_id('reported-fund',SOURCE,f['reported_fund_registry_id']);manager=stable_id('reported-manager',SOURCE,REG)
 cov='complete_reported_next_trading_day_transferable_security_lines_only_not_cutoff_shares_or_lookthrough'
 dates=sorted(f['tables']); common=dict(source_document_id=sid,source=SOURCE,source_document_publication_date=f['source_document_publication_date'],original_public_filing_date=None,latest_position_specific_amendment_date=None,source_vintage_available_from=f['source_vintage_available_from'],frequency='semiannual',coverage_type=cov)
 doc=dict(**common,jurisdiction='HU',source_url=META,attachment_url=f['attachment_url'],source_record_id=key,source_sha256=sha(payload),raw_source_sha256=f['raw_pdf_sha256'],raw_source_bytes=f['raw_pdf_bytes'],raw_metadata_sha256=f['raw_metadata_sha256'],raw_metadata_bytes=f['raw_metadata_bytes'],source_payload_kind=f['source_payload_kind'],attribution='Raiffeisen fund original report via Magyar Nemzeti Bank OAM; transformed factual extraction',license_url=HOME,license_status='conditional factual extraction; accuracy and transformation disclosure; no framing or raw redistribution',source_frequency='semiannual',portfolio_as_of_date=None,reported_portfolio_dates=dates,source_report_period_end=f['source_report_period_end'],reported_date_basis=f['reported_date_basis'],source_document_publication_display=f['publication_display_local'],source_document_publication_display_timezone=None,source_document_origin=f['document_origin'],retrieved_at=f['retrieved_at'],source_security_row_denominator=sum(len(t['rows']) for t in f['tables'].values()),valuation_currency_evidence=f['valuation_currency_evidence'],reported_cutoff_nav_facts=f['reported_cutoff_nav_facts'],valuation_currency=f['reported_fund_valuation_currency'])
 ents=[dict(entity_id=fund,reported_name=f['reported_fund_name'],reported_fund_registry_id=f['reported_fund_registry_id'],entity_type='fund_portfolio_not_share_class',reported_report_title_name=f['reported_fund_title_name'],source_document_id=sid,reported_manager_id=manager,reported_unit_share_classes=f['reported_unit_share_classes'],canonical_entity_id=None,ultimate_parent_id=None),dict(entity_id=manager,reported_name=MANAGER,reported_manager_registry_id=REG,entity_type='reported_fund_manager_not_owner',source_document_id=sid,canonical_entity_id=None,ultimate_parent_id=None)]
 secs=[];pos=[];hold=[];counts={}
 for date in dates:
  tab=f['tables'][date];duplicates=collections.Counter(x['reported_isin'] for x in tab['rows']);counts[date]=dict(rows=len(tab['rows']),duplicate_groups=sum(v>1 for v in duplicates.values()),duplicate_lines=sum(v for v in duplicates.values() if v>1),reported_subtotal=tab['reported_subtotal'],computed_value_sum=tab['computed_value_sum'],rounding_residual=tab['rounding_residual_reported_subtotal_less_source_rows'],valuation_currency=f['reported_fund_valuation_currency'])
  for i,row in enumerate(tab['rows'],1):
   sec=stable_id('reported-isin',row['reported_isin']) if row['isin_checksum_valid'] else stable_id('unresolved-reported-security',sid,date,str(i))
   secs.append(dict(security_id=sec,reported_name=row['reported_security_name'],reported_isin=row['reported_isin'],isin_checksum_valid=row['isin_checksum_valid'],source_document_id=sid,canonical_security_id=None))
   pid=stable_id('position-observation',sid,fund,date,str(i));duplicate=duplicates[row['reported_isin']]>1
   pos.append(dict(**common,position_id=pid,source_record_id=f'{key}:{date}:{i}',holder_observation_id=fund,holder_type='fund',reported_fund_name=f['reported_fund_name'],reported_manager_id=manager,security_id=sec,**row,portfolio_as_of_date=date,source_report_period_end=f['source_report_period_end'],reported_date_basis=f['reported_date_basis'],trade_date=None,shares=None,native_currency=row['reported_instrument_currency'],valuation_currency=f['reported_fund_valuation_currency'],market_value=None,ownership_percentage=None,ownership_denominator_shares=None,ultimate_parent_id=None,aggregation_eligibility='withheld_duplicate_nominal_value_fund_level_no_rollup_or_lookthrough',source_duplicate_isin=duplicate))
   reason='duplicate_reported_isin_distinct_source_lines_no_additive_rollup' if duplicate else ('source_isin_checksum_failed' if not row['isin_checksum_valid'] else ('historical_class_match_candidate_do_not_add_fund_and_underlying_portfolio' if 'reported_cross_fund_unit_class_candidate' in row else 'mixed_transferable_security_nominal_not_shares_no_parent_no_lookthrough'))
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
 r=dict(source=SOURCE,selected_documents=2,catalogue_report_links=17,selected_table_denominator=4,source_requests=0,maximum_network_attempts=6,canonical_eligible=0,canonical_merge_performed=False,raw_payload_redistributed=False,market_denominator=None,license_url=HOME,staged=[],failed=[]);start=time.monotonic();meta=None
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
      if re.search(r'\b'+ID+r'\b',line) or re.search(r'202[56]\.\d{2}\.\d{2}\.|Nagyságrend:|\b[A-Z]{1,2} sorozat\b|^\s*Nettó eszközérték\s+\d',line):
       facts.append(line.strip()[:220])
     (root/f'diagnostic_{a}.json').write_bytes(enc(dict(kind='bounded_factual_security_layout_diagnostic',raw_pdf_sha256=digests['raw_pdf_sha256'],lines=facts[:280])))
     raise
    r['staged'].append(stage(f,root/'staged'))
   except Exception as e:r['failed'].append(dict(attachment_id=a,error=type(e).__name__+': '+str(e)[:240],**digests))
   r['elapsed_seconds']=round(time.monotonic()-start,3);p.write_bytes(enc(r))
 r['elapsed_seconds']=round(time.monotonic()-start,3);p.write_bytes(enc(r));return r
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();r=batch(a.output);print(json.dumps(r,ensure_ascii=False,indent=2));raise SystemExit(2 if r['failed'] or len(r['staged'])!=2 else 0)
