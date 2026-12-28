"""在 Maya 2025 的 Python 脚本编辑器中运行，恢复当前场景的中文交付属性。"""
from maya import cmds


def restore():
    count = 0
    nodes = cmds.ls(type=['transform', 'mesh', 'file'], long=True) + cmds.ls(materials=True)
    for node in nodes:
        for attr in cmds.listAttr(node, userDefined=True) or []:
            plug = node + '.' + attr
            if cmds.getAttr(plug, type=True) != 'string':
                continue
            value = cmds.getAttr(plug) or ''
            if not value.startswith('utf8:'):
                continue
            try:
                label = bytes.fromhex(value[5:]).decode('utf-8')
            except ValueError:
                continue
            if cmds.getAttr(plug, settable=True):
                cmds.setAttr(plug, label, type='string')
        if not cmds.attributeQuery('deliveryNameUtf8', node=node, exists=True):
            continue
        encoded = cmds.getAttr(node + '.deliveryNameUtf8')
        if not encoded:
            continue
        label = bytes.fromhex(encoded).decode('utf-8')
        if not cmds.attributeQuery('deliveryName', node=node, exists=True):
            cmds.addAttr(node, ln='deliveryName', nn='交付名称', dt='string')
        cmds.setAttr(node + '.deliveryName', label, type='string')
        count += 1
    return count


if __name__ == '__main__':
    print('已恢复中文交付名称', restore())
