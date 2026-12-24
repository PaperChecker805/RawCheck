"""Full names of journals. Lists come with full or with short names, and the counts must not take them for two journals."""
import re
SHORT = dict(x.split('|') for x in '''nat|Nature
nat commun|Nature Communications
nat electron|Nature Electronics
nat mater|Nature Materials
nat nanotechnol|Nature Nanotechnology
nat photon|Nature Photonics
nat photonics|Nature Photonics
nat energy|Nature Energy
nat chem|Nature Chemistry
nat catal|Nature Catalysis
nat synth|Nature Synthesis
nat sensors|Nature Sensors
nat sens|Nature Sensors
nat mach intell|Nature Machine Intelligence
nat biomed eng|Nature Biomedical Engineering
nat med|Nature Medicine
nat methods|Nature Methods
nat biotechnol|Nature Biotechnology
nat neurosci|Nature Neuroscience
nat phys|Nature Physics
nat genet|Nature Genetics
nat cell biol|Nature Cell Biology
nat immunol|Nature Immunology
nat chem biol|Nature Chemical Biology
nat metab|Nature Metabolism
nat cancer|Nature Cancer
nat sustain|Nature Sustainability
nat geosci|Nature Geoscience
nat clim change|Nature Climate Change
nat comput sci|Nature Computational Science
nat water|Nature Water
nat food|Nature Food
nat hum behav|Nature Human Behaviour
nat struct mol biol|Nature Structural & Molecular Biology
commun biol|Communications Biology
commun mater|Communications Materials
commun chem|Communications Chemistry
commun phys|Communications Physics
commun eng|Communications Engineering
sci adv|Science Advances
sci robot|Science Robotics
sci transl med|Science Translational Medicine
sci immunol|Science Immunology
sci rep|Scientific Reports
sci data|Scientific Data
light sci appl|Light: Science & Applications
npj flex electron|npj Flexible Electronics
proc natl acad sci usa|Proceedings of the National Academy of Sciences
proc natl acad sci u s a|Proceedings of the National Academy of Sciences
pnas|Proceedings of the National Academy of Sciences
adv mater|Advanced Materials
adv funct mater|Advanced Functional Materials
adv energy mater|Advanced Energy Materials
adv electron mater|Advanced Electronic Materials
adv sci|Advanced Science
adv opt mater|Advanced Optical Materials
adv intell syst|Advanced Intelligent Systems
acs nano|ACS Nano
nano lett|Nano Letters
j am chem soc|Journal of the American Chemical Society
angew chem int ed|Angewandte Chemie International Edition
angew chem int ed engl|Angewandte Chemie International Edition
energy environ sci|Energy & Environmental Science
chem rev|Chemical Reviews
chem soc rev|Chemical Society Reviews
phys rev lett|Physical Review Letters
appl phys lett|Applied Physics Letters
cell rep|Cell Reports
int j neural syst|International Journal of Neural Systems
natl sci rev|National Science Review'''.split('\n'))


def full(j):
    j = (j or '').strip(); return SHORT.get(re.sub(r'\s+', ' ', re.sub(r'[.,&:]', ' ', j.lower())).strip(), j)
