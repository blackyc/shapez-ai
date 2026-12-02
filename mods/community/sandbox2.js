// @ts-nocheck
const METADATA = {
    website: "https://tobspr.io",
    author: "Tiny_Potato",
    name: "Infinite blueprint",
    version: "1",
    id: "infinite_blueprint",
    description: "With this mod, blueprints can be placed with no cost.",
    minimumGameVersion: ">=1.5.0",
    doesNotAffectSavegame: true,
};

class Mod extends shapez.Mod {
    init() {
        this.modInterface.replaceMethod(shapez.Blueprint, "getCost", function () {
            return 0;
        });
    }
}
