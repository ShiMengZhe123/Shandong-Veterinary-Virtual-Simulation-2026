"""在装配 MA 保存后的专用导出场景中运行。"""
from maya import cmds
from maya.api import OpenMaya as om


def prepare_assembled_skins():
    """让 FBX 导出器按装配空间的蒙皮矩阵重建角色绑定姿势。"""
    skins = [node for node in cmds.ls(type='skinCluster') if node.startswith('actor_')]
    poses = set()
    for skin in skins:
        poses.update(cmds.listConnections(skin + '.bindPose', source=True, destination=False, type='dagPose') or [])
    if poses:
        cmds.delete(list(poses))
    updated = set()
    for skin in skins:
        for index in cmds.getAttr(skin + '.matrix', multiIndices=True):
            matrix = skin + '.matrix[%d]' % index
            sources = cmds.listConnections(matrix, source=True, destination=False) or []
            if not sources or sources[0] in updated:
                continue
            joint = sources[0]
            if cmds.objExists(joint + '.bindPose'):
                rest = om.MMatrix(cmds.getAttr(skin + '.bindPreMatrix[%d]' % index)).inverse()
                cmds.setAttr(joint + '.bindPose', *rest, type='matrix')
                updated.add(joint)
        for shape in cmds.skinCluster(skin, query=True, geometry=True) or []:
            parent = cmds.listRelatives(shape, parent=True, fullPath=True)[0]
            if cmds.objExists(parent + '.bindPose'):
                cmds.setAttr(parent + '.bindPose', *cmds.getAttr(skin + '.geomMatrix'), type='matrix')
    return len(updated)
