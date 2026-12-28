
import * as THREE from 'three';
import {GLTFLoader} from '/vendor/addons/loaders/GLTFLoader.js';
import {OrbitControls} from '/vendor/addons/controls/OrbitControls.js';

export async function showModel(host, url) {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color('#e5eef0');
  const renderer = new THREE.WebGLRenderer({antialias:true});
  renderer.setPixelRatio(Math.min(devicePixelRatio, 1.5));
  const canvas = renderer.domElement;
  canvas.setAttribute('aria-label', '设备三维模型，可拖动旋转和滚轮缩放');
  const camera = new THREE.PerspectiveCamera(38, 1, .001, 10);
  const controls = new OrbitControls(camera, canvas);
  controls.enablePan = false;
  const key = new THREE.DirectionalLight('#fff9ee', 2.7);
  key.position.set(1, 2, 1);
  scene.add(key, new THREE.HemisphereLight('#ffffff', '#8b98a0', 2));
  let model;
  try {
    model = (await new GLTFLoader().loadAsync(url)).scene;
  } catch (error) {
    controls.dispose();
    renderer.dispose();
    throw error;
  }
  const bounds = new THREE.Box3().setFromObject(model);
  const center = bounds.getCenter(new THREE.Vector3());
  const size = bounds.getSize(new THREE.Vector3()).length();
  camera.far = Math.max(10, size * 6);
  controls.target.copy(center);
  camera.position.copy(center).add(new THREE.Vector3(.95, .78, 1.35).multiplyScalar(size));
  controls.minDistance = size * .3;
  controls.maxDistance = size * 4;
  scene.add(model);
  host.replaceChildren(canvas);
  const draw = () => {
    if (!host.clientWidth || !host.clientHeight) return;
    renderer.setSize(host.clientWidth, host.clientHeight, false);
    camera.aspect = host.clientWidth / host.clientHeight;
    camera.updateProjectionMatrix();
    renderer.render(scene, camera);
  };
  const resize = new ResizeObserver(draw);
  resize.observe(host);
  controls.addEventListener('change', draw);
  controls.update();
  draw();
  return () => {
    resize.disconnect();
    controls.dispose();
    const geometries = new Set(), materials = new Set(), textures = new Set();
    model.traverse(node => {
      if (!node.isMesh) return;
      geometries.add(node.geometry);
      for (const material of [node.material].flat()) {
        materials.add(material);
        for (const value of Object.values(material)) if (value?.isTexture) textures.add(value);
      }
    });
    for (const resource of [...geometries, ...materials, ...textures]) resource.dispose();
    renderer.dispose();
    renderer.forceContextLoss();
    canvas.remove();
  };
}

