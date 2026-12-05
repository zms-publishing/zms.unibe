from Products.zms._confmanager import ConfManager
from ZPublisher import zpublish
from zms.unibe.helpers.system import equip_cmstest

"""
Apply security assertions by ModuleSecurityInfo()
"""
print('Monkeypatch: Products.zms._confmanager.ConfManager.getConfProperty')
@zpublish
def getConfProperty(self, key, default=None, REQUEST=None):
    value = self.get_conf_property(key, default, REQUEST)
    if key in ('ASP.ip_or_domain', 'UniBE.Server'):
        return equip_cmstest(value)
    return value

ConfManager.getConfProperty = getConfProperty
