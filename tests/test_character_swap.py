"""The numeric half of character-swap on a small synthetic rig: no Blender, Studio or game."""

import importlib.util
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HAS_NUMPY = importlib.util.find_spec("numpy") is not None

# game joints in Blender axes (x right, y back, z up): a T-pose with arms straight out
GAME = {"Hips": (0, 0, 1.0), "Spine": (0, 0, 1.1), "Spine1": (0, 0, 1.2), "Spine2": (0, 0, 1.3), "Spine3": (0, 0, 1.4),
        "Neck": (0, 0, 1.55), "Neck1": (0, 0, 1.6), "Head": (0, 0, 1.65)}
for sign, side in ((1, "Left"), (-1, "Right")):
    GAME |= {f"{side}Shoulder": (0.05 * sign, 0, 1.5), f"{side}Arm": (0.2 * sign, 0, 1.5),
             f"{side}ForeArm": (0.5 * sign, 0, 1.5), f"{side}Hand": (0.8 * sign, 0, 1.5),
             f"{side}UpLeg": (0.1 * sign, 0, 1.0), f"{side}Leg": (0.1 * sign, 0, 0.5),
             f"{side}Foot": (0.1 * sign, 0, 0.1), f"{side}ToeBase": (0.1 * sign, -0.15, 0.0)}
    for i in range(4):
        GAME |= {f"RM_{side}ForeArm_0{i + 1}": ((0.5 + 0.1 * i) * sign, 0, 1.5),
                 f"RM_{side}Arm_0{i + 1}": ((0.2 + 0.1 * i) * sign, 0, 1.5),
                 f"RM_{side}UpLeg_0{i + 1}": (0.1 * sign, 0, 1.0 - 0.5 * i / 3),
                 f"RM_{side}Leg_0{i + 1}": (0.1 * sign, 0, 0.5 - 0.4 * i / 3)}


@unittest.skipUnless(HAS_NUMPY, "character-swap extra (numpy) not installed")
class FitAndWriteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(ROOT / "tools" / "character_swap"))
        import fit_reskin
        import glb_writer
        import numpy as np
        cls.np, cls.fit, cls.glb = np, fit_reskin, glb_writer

    @classmethod
    def tearDownClass(cls):
        sys.path.remove(str(ROOT / "tools" / "character_swap"))

    def source(self):
        """The same body twice as large, moved, arms hanging 45 degrees down, bound at its own rest pose."""
        np = self.np
        joints = {"cf_J_Hips": ("", (0, 0, 1.0)), "cf_J_Spine03": ("cf_J_Hips", (0, 0, 1.4)),
                  "cf_J_Neck": ("cf_J_Spine03", (0, 0, 1.55)), "cf_J_Head": ("cf_J_Neck", (0, 0, 1.65))}
        drop = np.sqrt(0.5)
        for sign, s in ((1, "L"), (-1, "R")):
            shoulder = np.array([0.2 * sign, 0, 1.5])
            down = np.array([drop * sign, 0, -drop])
            joints |= {f"cf_J_Shoulder_{s}": ("cf_J_Spine03", (0.05 * sign, 0, 1.5)),
                       f"cf_J_ArmUp00_{s}": (f"cf_J_Shoulder_{s}", tuple(shoulder)),
                       f"cf_J_ArmLow01_{s}": (f"cf_J_ArmUp00_{s}", tuple(shoulder + 0.3 * down)),
                       f"cf_J_Hand_{s}": (f"cf_J_ArmLow01_{s}", tuple(shoulder + 0.6 * down)),
                       f"cf_J_LegUp00_{s}": ("cf_J_Hips", (0.1 * sign, 0, 1.0)),
                       f"cf_J_LegLow01_{s}": (f"cf_J_LegUp00_{s}", (0.1 * sign, 0, 0.5)),
                       f"cf_J_Foot01_{s}": (f"cf_J_LegLow01_{s}", (0.1 * sign, 0, 0.1)),
                       f"cf_J_Toes01_{s}": (f"cf_J_Foot01_{s}", (0.1 * sign, -0.15, 0.0))}
        names = list(joints)
        heads = np.array([joints[n][1] for n in names]) * 2 + [0.3, -0.2, 0.5]
        bind = {}
        for name, (x, y, z) in zip(names, heads):       # FBX: centimetres, y up
            link = np.eye(4)
            link[:3, 3] = [x * 100, z * 100, -y * 100]
            bind[name] = {"link": link}
        at = lambda n: heads[names.index(n)]
        # a point halfway down the left forearm, one on the right shin, one on the chest shared by two bones
        points = np.array([(at("cf_J_ArmLow01_L") + at("cf_J_Hand_L")) / 2,
                           (at("cf_J_LegLow01_R") + at("cf_J_Foot01_R")) / 2, at("cf_J_Spine03")])
        weights = np.array([[0, names.index("cf_J_ArmLow01_L"), 1], [1, names.index("cf_J_LegLow01_R"), 3],
                            [2, names.index("cf_J_Spine03"), 1], [2, names.index("cf_J_Neck"), 1]], float)
        dump = {"bone_names": names, "bone_head": heads,
                "bone_parent": np.array([names.index(p) if p else -1 for p, _ in joints.values()]),
                "m|pos": points, "m|nrm": np.tile([0.0, -1, 0], (3, 1)), "m|w": weights, "m|rigid": np.array([""])}
        return dump, bind

    def skeleton(self):
        np = self.np
        names, model = list(GAME), []
        for x, y, z in GAME.values():
            row = np.eye(4)
            row[3, :3] = [x, z, -y]
            model.append(row)
        parents = [-1] + [0] * (len(names) - 1)
        return names, parents, [model[0]] + [m @ np.linalg.inv(model[0]) for m in model[1:]], model

    def test_a_reposed_character_lands_on_the_game_rig_and_survives_the_glb(self):
        np, skel, (dump, bind) = self.np, self.skeleton(), self.source()
        delta, report, G, gidx = self.fit.fit({}, dump, bind, skel)
        self.assertLess(report["bind_affine_resid"], 1e-6)
        pos, nrm, joints, weights = self.fit.reskin_mesh("m", dump, delta, G, gidx, {}, {})
        # the hanging arm is turned into the T-pose: its middle sits between the game's elbow and wrist
        np.testing.assert_allclose(pos[0], [0.65, 1.5, 0], atol=0.02)
        np.testing.assert_allclose(pos[1], [-0.1, 0.3, 0], atol=0.02)
        np.testing.assert_allclose(weights.sum(1), 1, atol=1e-6)
        self.assertEqual(weights.shape[1], 4)
        bones = [{skel[0][j] for j, w in zip(js, ws) if w > 0} for js, ws in zip(joints, weights)]
        self.assertEqual(bones[0], {"RM_LeftForeArm_02", "RM_LeftForeArm_03"})
        self.assertEqual(bones[1], {"RM_RightLeg_02", "RM_RightLeg_03"})
        self.assertIn("Spine3", bones[2])

        glb = self.glb.GLB()
        skin = glb.skeleton(*skel)
        glb.skinned_mesh("RS_LOD0_SECTION0_Top", [dict(pos=pos, nrm=nrm, uv=np.zeros((3, 2)), joints=joints,
                                                       weights=weights, idx=np.array([0, 1, 2]),
                                                       material=glb.material("Top"))], skin)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "x.glb"
            glb.save(path)
            raw = path.read_bytes()
        magic, version, total, length, kind = struct.unpack_from("<4sIIII", raw)
        self.assertEqual((magic, version, total, kind), (b"glTF", 2, len(raw), 0x4E4F534A))
        doc, blob = json.loads(raw[20:20 + length]), raw[28 + length:]

        def read(index, dtype, width):
            a = doc["accessors"][index]
            start = doc["bufferViews"][a["bufferView"]]["byteOffset"]
            return np.frombuffer(blob, dtype, a["count"] * width, start).reshape(-1, width)

        attrs = doc["meshes"][0]["primitives"][0]["attributes"]
        p, j, w = read(attrs["POSITION"], "<f4", 3), read(attrs["JOINTS_0"], "<u2", 4), read(attrs["WEIGHTS_0"], "<f4", 4)
        inverse = read(doc["skins"][0]["inverseBindMatrices"], "<f4", 16).reshape(-1, 4, 4).transpose(0, 2, 1)
        world = {}

        def walk(node, parent):
            n, local = doc["nodes"][node], np.eye(4)
            local[:3, 3] = n["translation"]             # this rig has no joint rotation
            np.testing.assert_allclose(n["rotation"], [0, 0, 0, 1], atol=1e-6)
            world[node] = parent @ local
            for child in n.get("children", []):
                walk(child, world[node])
        walk(doc["skins"][0]["skeleton"], np.eye(4))
        # the bind pose must be the game's: skinning in the rest pose moves no vertex
        for point, js, ws in zip(p, j, w):
            skinned = sum(weight * (world[doc["skins"][0]["joints"][k]] @ inverse[k] @ np.append(point, 1))
                          for k, weight in zip(js, ws))
            np.testing.assert_allclose(skinned[:3], point, atol=1e-5)


if __name__ == "__main__":
    unittest.main()
