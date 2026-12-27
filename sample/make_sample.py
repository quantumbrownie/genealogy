#!/usr/bin/env python3
"""Writes sample/full.json, an invented family. Nobody in it is real."""
import json, os

P = lambda name, sure='confirmed', **k: {'name': name, 'sure': sure, **k}
people = {
 'r': P('Robin Ashgrove', 'told', born='1994', birthPlace='Ballarat, Victoria, Australia', notes='The centre of this sample tree. Everyone here is invented.'),
 'rf': P('Daniel Ashgrove', 'told', born='1962', birthPlace='Ballarat, Victoria, Australia', work='Bus driver'),
 'rm': P('Sofia Moretti', 'told', born='1965', birthPlace='Melbourne, Australia', work='Vet'),
 'rff': P('Walter Ashgrove', born='3 May 1931', died='12 Sep 2009', birthPlace='Ballarat, Victoria, Australia', deathPlace='Ballarat, Victoria, Australia', work='Clockmaker', notes='Mended the town hall clock for thirty years.', rec=['wedding']),
 'rfm': P('Edith Ashgrove', maiden='Edith Fernsby', born='1934', died='2015', birthPlace='Bendigo, Victoria, Australia', deathPlace='Ballarat, Victoria, Australia', rec=['wedding']),
 'rmf': P('Carlo Moretti', born='1928', died='1999', birthPlace='Trieste, Italy', deathPlace='Melbourne, Australia', work='Tiler', notes='Came to Melbourne by ship in 1952.', rec=['ship']),
 'rmm': P('Eleni Moretti', maiden='Eleni Vourla', native='Ελένη Βουρλά', born='1935', died='2018', birthPlace='Patras, Greece', deathPlace='Melbourne, Australia', private='The family still argues about the recipe for her walnut cake.'),
 'rfff': P('Herbert Ashgrove', born='1899', died='1971', birthPlace='Ballarat, Victoria, Australia', deathPlace='Fernhollow, Victoria, Australia', work='Orchardist'),
 'rffm': P('Ivy Ashgrove', maiden='Ivy Quennell', born='1903', died='1988', birthPlace='Geelong, Victoria, Australia', deathPlace='Ballarat, Victoria, Australia'),
 'rfmf': P('Thomas Fernsby', born='1901', died='1969', birthPlace='York, England', deathPlace='Bendigo, Victoria, Australia', work='Printer'),
 'rfmm': P('Nora Fernsby', maiden='Nora Kilbane', born='1906', died='1992', birthPlace='Kilkenny, Ireland', deathPlace='Bendigo, Victoria, Australia'),
 'rmff': P('Pietro Moretti', born='1896', died='1960', birthPlace='Trieste, Italy', deathPlace='Trieste, Italy'),
 'rmfm': P('Lucia Moretti', maiden='Lucia Zanin', born='c. 1901', died='1974', birthPlace='Udine, Italy', deathPlace='Trieste, Italy'),
 'rmmf': P('Nikos Vourlas', native='Νίκος Βουρλάς', born='1905', died='1981', birthPlace='Patras, Greece', deathPlace='Patras, Greece', work='Fisherman'),
 'rffff': P('Samuel Ashgrove', born='c. 1865', died='1932', birthPlace='Norwich, England', deathPlace='Ballarat, Victoria, Australia', notes='Arrived as a young man and planted the first apple trees.'),
 'rfffm': P('Jane Ashgrove', maiden='Jane Pellow', born='1870', died='1944', birthPlace='Bendigo, Victoria, Australia', deathPlace='Ballarat, Victoria, Australia'),
 'rfffff': P('Josiah Ashgrove', 'unsure', born='c. 1838', lives='Norwich, England', notes='Very likely Samuel’s father. The names and the place match, but no record joins them yet.'),
 'rfffmf': P('William Pellow', born='1841', died='1909', birthPlace='Falmouth, Cornwall, England', deathPlace='Bendigo, Victoria, Australia', work='Miner'),
 'rfffmm': P('Hannah Pellow', 'unsure', maiden='Hannah Trewin', born='c. 1845', birthLikely='England', abroad='likely', died='1901', deathPlace='Bendigo, Victoria, Australia'),
}
K = lambda name, under, sex, sure='confirmed', **k: {'name': name, 'under': under, 'sex': sex, 'sure': sure, **k}
kin = {
 'mia': K('Mia Ashgrove', 'rf', 'f', 'told', born='1997', order=1),
 'peter': K('Peter Ashgrove', 'rff', 'm', 'told', born='1959', order=2, spouse='Helen Marsh'),
 'tess': K('Tess Ashgrove', 'peter', 'f', 'told', born='1990', order=3),
 'olive': K('Olive Ashgrove', 'rfff', 'f', born='1927', died='1930', order=4, notes='Died of diphtheria, aged two.'),
 'george': K('George Ashgrove', 'rffff', 'm', born='1895', died='1917', order=5, birthPlace='Ballarat, Victoria, Australia', deathPlace='Belgium'),
 'marco': K('Marco Moretti', 'rmff', 'm', born='1925', birthLikely='Italy', died='2003', order=6, spouse='Anna Furlan'),
 'livia': K('Livia Moretti', 'marco', 'f', 'told', born='1956', order=7),
 'maria': K('Maria Vourla', 'rmmf', 'f', 'unsure', born='c. 1930', died='1941', order=8, half=True, notes='From Nikos’s first marriage.'),
 'ernest': K('Ernest Ashgrove', 'rffff', 'm', 'lead', born='1901', order=9, notes='A name in a hotel register. Nothing links him to the family yet.'),
}
records = {
 'wedding': {'title': 'Walter and Edith’s wedding notice', 'kind': 'Newspaper notice', 'when': '1957', 'order': 1957, 'people': ['rff', 'rfm'], 'status': 'found', 'note': 'Names both sets of parents.', 'text': 'ASHGROVE–FERNSBY. At St Bride’s, Fernhollow, Walter, second child of Herbert and Ivy, to Edith, daughter of Thomas and Nora.'},
 'ship': {'title': 'Carlo’s passenger card', 'kind': 'Arrival record', 'when': '9 Mar 1952', 'order': 1952.2, 'people': ['rmf'], 'status': 'found', 'note': 'Gives his birthplace as Trieste and his trade as tiler.', 'private': 'Also lists a debt to the shipping company.'},
 'josiah': {'title': 'Is Josiah Samuel’s father?', 'kind': 'Parish registers', 'when': '1860s', 'order': 1, 'people': ['rffff', 'rfffff'], 'status': 'lead', 'rank': 'top', 'place': 1, 'gist': 'One baptism entry would settle it.', 'note': 'A baptism in Norwich in about 1865 naming Josiah as the father would settle it.'},
 'hannah': {'title': 'Where was Hannah Trewin born?', 'kind': 'Marriage certificate', 'when': 'c. 1845', 'order': 2, 'people': ['rfffmm'], 'status': 'lead', 'rank': 'top', 'place': 2, 'gist': 'Her marriage certificate should name the town.', 'note': 'She was very likely born overseas, but no record says where.', 'needs': [{'kind': 'To order', 'what': 'Order Hannah and William’s marriage certificate', 'at': 2}]},
 'orchardphoto': {'title': 'Who is in the orchard photo?', 'kind': 'Family photo', 'when': 'c. 1910', 'order': 3, 'people': ['rffff', 'rfffm'], 'status': 'lead', 'gist': 'Five people stand by the gate, and only two are named.', 'note': 'Samuel and Jane are named on the back. The other three are not.', 'needs': [{'kind': 'To ask', 'what': 'Ask Peter if he knows the three on the left', 'at': 1}, {'kind': 'To ask', 'what': 'Ask Tess to scan the back of the photo', 'at': 3}]},
 'halcyon': {'title': 'Did Samuel sail on the Halcyon?', 'kind': 'Passenger list', 'when': '1884', 'order': 4, 'people': ['rffff'], 'status': 'lead', 'rank': 'dead', 'place': 1, 'end': 'Someone else', 'gist': 'That Samuel Ashgrove was a man of fifty.', 'note': 'The list has a Samuel Ashgrove, but his age is thirty years out.'},
 'nikos1': {'title': 'Who was Nikos’s first wife?', 'kind': 'Church registers', 'when': '1920s', 'order': 5, 'people': ['rmmf'], 'status': 'lead', 'note': 'Only their daughter Maria is remembered. The marriage should be in a Patras church register.'},
}
events = {
 'orchard': {'title': 'The first apple trees go in', 'when': '1889', 'place': 'Fernhollow, Victoria, Australia', 'people': ['rffff'], 'sure': 'told', 'text': 'Samuel planted forty trees. Three are said to be standing.'},
 'arrive52': {'title': 'Carlo lands in Melbourne', 'when': '9 Mar 1952', 'place': 'Melbourne, Australia', 'people': ['rmf'], 'sure': 'confirmed'},
}
story = {
 'c1': {'order': 1, 'dates': '1889 to 1932', 'title': 'Forty apple trees', 'paras': ['Samuel Ashgrove came out from Norwich and planted an orchard at Fernhollow, outside Ballarat.', 'His son Herbert kept it going until 1971.']},
 'c2': {'order': 2, 'dates': '1952 onwards', 'title': 'Trieste, Patras, Melbourne', 'paras': ['Carlo Moretti and Eleni Vourla met at an English class in Carlton.']},
}
groups = {'orchardists': {'title': 'The orchard', 'section': 'Places', 'when': '1889 to 1971', 'order': 1, 'people': ['rffff', 'rfffm', 'rfff', 'rffm', 'rff']}}

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'full.json')
json.dump({'people': people, 'kin': kin, 'records': records, 'events': events, 'story': story, 'groups': groups}, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('wrote', out)
