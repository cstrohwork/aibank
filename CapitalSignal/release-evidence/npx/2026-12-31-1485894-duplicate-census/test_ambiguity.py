"""Synthetic, no source data or admission."""
import ambiguity as a
import xml.etree.ElementTree as E
base='<proxyTable><issuerName>EXAMPLE</issuerName><cusip>123456789</cusip><meetingDate>2026-06-01</meetingDate><voteDescription>Proposal</voteDescription><voteSeries>S000123456</voteSeries><vote><voteRecord><howVoted>FOR</howVoted><sharesVoted>2</sharesVoted></voteRecord></vote></proxyTable>'
r=a.analyze_node(E.fromstring(base),1)
q=a.analyze_node(E.fromstring(base.replace('<meetingDate>','<isin>US1234567890</isin><voteSource>ISSUER</voteSource><meetingDate>')),1)
assert r[1]!=q[1] and r[2]==q[2] and r[3]==q[3]
assert r[5]=='[]' and q[5]=='[["voteSource",{},"ISSUER",[]]]'
u=a.analyze_node(E.fromstring(base.replace('FOR','AGAINST')),1)
assert r[2]==u[2] and r[3]!=u[3]
v=a.analyze_node(E.fromstring(base.replace('<meetingDate>2026-06-01</meetingDate><voteDescription>Proposal</voteDescription>','<voteDescription>Proposal</voteDescription><meetingDate>2026-06-01</meetingDate>')),1)
assert r[2]==v[2] and r[3]!=v[3]
try:
 a.analyze_node(E.fromstring(base.replace('<meetingDate>','<voteSource>X</voteSource><voteSource>Y</voteSource><meetingDate>')),1)
except ValueError:pass
else:raise AssertionError('duplicate direct source field admitted')
print('4 exact synthetic tests: insertion allowed only projection; direction/order changes distinct; duplicate rejected')
