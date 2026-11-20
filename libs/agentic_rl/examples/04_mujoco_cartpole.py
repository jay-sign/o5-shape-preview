"""Optional PPO cart-pole task built through the MuJoCo control adapter."""
from pathlib import Path

from agentic_rl import MuJoCoControlEnv, RLTask
from agentic_rl.rl.sb3 import SB3Policy

MODEL_XML = """<mujoco model="sandbox_cartpole">
  <compiler angle="radian"/>
  <option timestep="0.01" gravity="0 0 -9.81" integrator="implicitfast"/>
  <default><joint damping="0.05"/><geom contype="1" conaffinity="1" density="500"/></default>
  <worldbody>
    <geom name="floor" type="plane" size="4 4 0.1" pos="0 0 0"/>
    <body name="cart" pos="0 0 0.18">
      <joint name="cart_slide" type="slide" axis="1 0 0" range="-2 2" limited="true"/>
      <geom type="box" size="0.18 0.12 0.08"/>
      <body name="pole" pos="0 0 0.08">
        <joint name="pole_hinge" type="hinge" axis="0 1 0"/>
        <geom type="capsule" fromto="0 0 0 0 0 0.8" size="0.035"/>
      </body>
    </body>
  </worldbody>
  <actuator><motor joint="cart_slide" ctrlrange="-10 10" ctrllimited="true"/></actuator>
</mujoco>"""


def main():
    output = Path(__file__).resolve().parents[1] / "outputs"
    output.mkdir(parents=True, exist_ok=True)
    world_file = output / "cartpole.xml"
    world_file.write_text(MODEL_XML, encoding="utf-8")

    import numpy as np
    try:
        import gymnasium as gym
        observation_space = gym.spaces.Box(
            low=np.asarray([-2.0, -3.2, -10.0, -20.0], dtype=np.float32),
            high=np.asarray([2.0, 3.2, 10.0, 20.0], dtype=np.float32),
            dtype=np.float32,
        )
        action_space = gym.spaces.Box(low=-1.0, high=1.0, shape=(1,), dtype=np.float32)
    except ModuleNotFoundError:
        from dataclasses import dataclass
        @dataclass
        class Space:
            shape: tuple[int, ...]
        observation_space = Space(shape=(4,))
        action_space = Space(shape=(1,))

    def environment_factory():
        return MuJoCoControlEnv(
            world_file,
            observe=lambda model, data: [*data.qpos, *data.qvel],
            apply_action=lambda model, data, action: data.ctrl.__setitem__(0, float(action[0]) * 10.0),
            reward=lambda model, data, action: 1.0 - 0.1 * abs(float(data.qpos[1])) - 0.001 * float(action[0]) ** 2,
            terminated=lambda model, data: abs(float(data.qpos[1])) > 0.5 or abs(float(data.qpos[0])) > 2.0,
            action_repeat=2,
            max_episode_steps=500,
            observation_space=observation_space,
            action_space=action_space,
        )

    task = RLTask("mujoco_cartpole", environment_factory)
    trained = task.train(algorithm="PPO", total_timesteps=100_000, seed=13, trainer_config={"device": "cpu"})
    evaluation = task.evaluate(trained.policy, seeds=[401, 402, 403, 404, 405, 406, 407, 408, 409, 410])
    artifact = trained.policy.save(output / "cartpole_ppo")
    print("Training:", trained.history)
    print("Held-out evaluation:", evaluation)
    print("Policy artifact:", artifact)


if __name__ == "__main__":
    main()

