// US-only supplementary cache cohort. Frozen equals baseline for these paths.
// Rank by signed compressed size delta descending, then by CIK ascending.
import {calculate as prior,visible,bridge,availability,alignment,annualPath} from "./us_cash_scope136.mjs";
import {catalog} from "./us_cash_strip_scope121.mjs";
export {visible,bridge,availability,alignment,annualPath};
const revision="432d5d9a2bc999c402c4bdd7afe5d69623ee3595",version="cs227.us.delta.145.1",vintage="2026-12-23";
const scope={"start":657,"end":720,"denominator":862,"baseline":"b5457adbec3a48f4549bc3f2c39a6ebd20a67135","current":"d3045f58fb8f51751f544a5e166103bcbab8e00c","frozen":"fc12aa5c610192395cdedbc364d8cda94f6427a1","projection":"901e669be19f11fae4cf697639ca95f5a80cb7d5","current_denominator":2734,"prior_denominator":1872,"byte_deltas":[-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3]};
const files=[
  "0001791706-ed3c33378d3d9e204187032318c4162ca041ba61aa56ce80e3d01a648da97cd8.json",
  "0001792580-72aca2a5679989ec46dc35aad52c938f83e911228ee92f4fe202667699a2f63f.json",
  "0001793659-fdef41d9f8bc7f64839c8c8b8a06c9b35c8fe20b0be04b3ea49f876de38f90e3.json",
  "0001794515-4bf8a366d3bd397f87dcb44cf62cc9a3f49b82cf712248cd41a8eb0726723741.json",
  "0001794669-c1cd43bff349ca71366231ec074064eaa476885a383fec546859af3c1a011e08.json",
  "0001796209-27592d45e0bd10a07910245665b801681d81bbed48cd136b43a54570923d590d.json",
  "0001801368-a62e6a3a99ab3d8b87ca878dc9b043abf89238e6fe98d10212349ce50e381992.json",
  "0001802665-3acba22be7357e61cf693a9c3c5c636ba67ea45ba59a22856c13e496a98bcce3.json",
  "0001810546-ab16a5d53efa1120e75ceadce44408dcf1889dcb85c78d9d8b47eeb11408fba0.json",
  "0001811074-2b006e7903b71a80385297b63d5944d3b7f6ed5ab019b3f0499529c69c578227.json",
  "0001822993-efdcb5906c87759d43744698387c4a75fb6bb1516feca23de94195f49fbf1858.json",
  "0001823529-57ceaf161f709ecd8ab77a5d06ce7dff69ace82e1e14c2749543ef18e04b7654.json",
  "0001825088-ed94f849056ad9cd540d898ad38f01b9a80cf92790c353267541748ea97c4f10.json",
  "0001832466-c334e97e9a3f18b2515e146d4e06b8f564b331836d6ee3d587972af780488350.json",
  "0001834622-14f578daa983cfc95c73ecd2b9f419a5f077948c14089e88361e289205d1fb73.json",
  "0001837240-1a1783f86861ab91270800d2ab8fa30a4fd16163bb4f411c5e710399e811b9b7.json",
  "0001842022-296e867980e1befd19ce0cde9618226d0a28d1ebb0aaacf51e57544d9156cebf.json",
  "0001845815-03d5dad96acf93560c79dccb458bcd337e5241f7c78243b8b50998979de411e0.json",
  "0001852131-3bbe3f88be6bbe4c9df184f9e316072ab098e20b87a7f861b937e444fdf686d2.json",
  "0001852244-e6843f221ce1664f605f1d3befb610c834135b735aee89fd4b54cd65c194e6d3.json",
  "0001855612-b1c516b3529ccda06ebd5f913635b72adab5a38465fe047716797c86ba2deb19.json",
  "0001856314-f07c7840a0cb084c27ad875fc92b514bf947bdded6e846a72732f5399d015537.json",
  "0001856485-8b5dd2655d215391770a95f707c8e051cb5e02b4813ddea7bda4c7d2c683e37a.json",
  "0001858681-44cf4df159f9517a72d742c7cb4aace5a6282d94f9fee538ddae9502121614c9.json",
  "0001866175-a337dc6444de04bd643fbe1873fd21170234c5bbdfda6549b60182094316b585.json",
  "0001868275-129350a2219055fac53c46952c5dbf88c5904e559624ab8e6b3513acb42965b1.json",
  "0001869198-de3b20879a329837af48fcab398b5b26aa828af0e73adad0a7aa6d87e6e25db9.json",
  "0002028336-1eda9c7a3b246c22c40a43fff338d07354453191361bd6db7363a75c37c61449.json",
  "0000872912-bf705c0c0219052bbddbe59d5af28665b8eab1f98dc6b061b84df01ba343376a.json",
  "0000895728-42af5e0fa3033309a546c0c4a240ad641153410d1eace8e580f7fb6ab13d5075.json",
  "0000913290-fff973357d657c45bd95c991cfd8fda1ba2ab98b705fdd3d5fe939251a9c96e0.json",
  "0000937966-dbc3f0e9005cf129bbd9d9c929b59a24d24d991a5b5834f8f1ee79b318e9b8fb.json",
  "0001001085-1b92ec75e8026db78de28783965f8134f4c0da4e10056357ecdd7ef1d5d171a8.json",
  "0001030894-b881c88272721c0cff3cddd830c36dedba23b3ecc5ac25e3b627b2b9866f2ee1.json",
  "0001061630-f4fcc0902b9d2f61d2b2335dd29df28cd78c27f2eb874144b52d7cb038828cbb.json",
  "0001065059-d73a366b223c22b4fe7ab44e65495a118edad334e1df38e1e713d95346e9ced5.json",
  "0001065696-0fa25af1bde0c46a32946201440e0e37dbdc6d664f3cf9549176e6fbf497fb3f.json",
  "0001067294-f0e37f2eb73f8b7dd0bbecda4da7fba2aec70f7c1c0220d03870f75ad3be62f9.json",
  "0001067983-e2c7f9aee2b6525a43f5ac9d04c14ee3a8cf84fcbea8388d403a534c78035a0c.json",
  "0001070423-cfd760f512ee70c26fa62ebbedee20277462deaec08eda5bca444055cf68896a.json",
  "0001075531-69eb5c66559b0ac6c9414c6d1162d63a2e0e7e3adc0dcb71f319725bf0f77c7f.json",
  "0001077183-49fc517f365198f17d538fdd77ed000b0adfe94c2f843d9bc369b5bdbe2bedf2.json",
  "0001080014-c33e1080c60e68f51abb72aec249a5485fe839d8e847da20d99e2f53f1f90d79.json",
  "0001083446-726a8bc33af6a26200a98e7584463616a68fcd0c80d14e1b070567906bf7c6e1.json",
  "0001094285-63b57e60128f5d0bce15e1ae58765ef7214bfb7ce2ca0986bcb5a117b101ea7b.json",
  "0001095073-741babd59b85abccc51e66d6549769976185c2c42a243b177e7f372c396fad11.json",
  "0001097149-cba41bbe976f6b18d40f29cc260b3bfbb98b46cca77c4cf11df0dbfbfc4f340b.json",
  "0001099219-e97897571d78a26d962959996e4feb7a45d7fc47c140363615e906bca3acb1dc.json",
  "0001101215-8c25ce034587ec4a05d8bf79c62b188ad4c7d13011fd688d3f21c9833feb8b73.json",
  "0001101239-f27184f0351830a477004e411bbe47bfa132e752a025b1b272aaa8efcd62ffa9.json",
  "0001107843-fa5f99eef7c0b4f13172756ddc421ed60186f8fbf2210dd9ea3ee5d3114c66f0.json",
  "0001110646-078b387cce674b77107875887d45143e4af6139a0e26a7b3eccfd7c4e65c4cdd.json",
  "0001110803-862858ad0d21f6767877408e034e1a6c3797562efe2a32c3e68694a58a897142.json",
  "0001121788-d4dd02eb3f4019d489b884ac681a12912567905c10531da84bc45d2051b9b367.json",
  "0001122411-9f7f7104da6bdf6f7dd43cb206013b052ec055bb423272b6911b388df3fac995.json",
  "0001124198-eba292c380011782176cf41b58ac34246ba0bd7c2cf28081e3ae4c1a17de1f9a.json",
  "0001130310-aa7cd4f6ac8a8719e5c2160f3f19d10cfcdb248eaad46440192639f24ab976b9.json",
  "0001130464-14ce49ac3204fed32a06468d335eafa0c1444a875dc7f8624af695f39183cd3c.json",
  "0001137789-186ab0b388b5d026869b4fb9303a201e866c1eef6d34ee2ba61f1b5da572dd9d.json",
  "0001140536-1096a22b174d18b9e837971810dc4d7d53bdfc4385c9fb5154475b7733c21ef9.json",
  "0001142417-accb9b78b7ae15746c8c4e7aa56e73d85066757d38443a69df0312e34c5f98cb.json",
  "0001145197-ec66802433fa7d06db867330741e7f4f1e0a8a683b6c545f12148953f93d9528.json",
  "0001159036-efd0de1a0e89152ac73f5686a3b35518a3d82c8ac6da8d7ab143e49202b44ea7.json",
  "0001169770-b5481e754195f2cb5867f8dc8f8577ae0f160d4198b504ce329d10e20ead581c.json"
];
const facts=[
  [
    "0001791706",
    "b62f3c8cf69e4c6e07796aba28d453cd3cb49be6",
    "e79ef9b960191a7eaa8d857c233430599d4e73e75de3dce499471027883ddc0f",
    "b1596b4ede8cc924c7383e7515e4c04125e7c0603dda989c6fa43ea2a0ec35eb",
    657,
    "ccbf06468cf89de0e1c14fc4771ab4261d7b8fca"
  ],
  [
    "0001792580",
    "8d4db2a8ad2719c5733be33dc3e9092ec3a7e0d6",
    "c5333795103f291621f08846561cc72009ad319e1f7f7eba7d258ac6a1927dab",
    "4ec02cb3aca815cf681452f77ecf922d36d29483259237c595f1cfdeac54ab84",
    658,
    "b3e1ca5fd1f0bcbb20b056d354402c5dbfa51688"
  ],
  [
    "0001793659",
    "9640a9868bb9fc006b4ee833853e51b57d58de0f",
    "d9d6cfe647c5e568f07c09628f6616f9948ed43e879959efe99856ccf689cb5e",
    "d11022fbb4b3c104a94e9f8ada4384cc2daf6b562cde2f0d4a3129f2f0e035ba",
    659,
    "9f5bd09f24a363aa37e11e53f75b399283c6bda1"
  ],
  [
    "0001794515",
    "ca6658ad1018b06e2dffd1f95e388df1199f686a",
    "27d760d30514632c00486412a60e3bc7256e4516bd45df768843b4d47e752669",
    "c4df5bc6f85e7c9c714a01ee59863fe5a7ce7b6faa05c172cb5671ced9857dc3",
    660,
    "49029054bb2f5f9c6f41d7f249e60af2b53103f7"
  ],
  [
    "0001794669",
    "214f6c7bc35333af1d77b6e797dd58edbcd39308",
    "a898b3db6443b40a1ef55d0676ecb1814d350746eefd82c9e9d9219698e28f3a",
    "cb766d9807420a0f238dcfb698d9721f1ee3a50a187cafb79b29ce35dc480032",
    661,
    "d9779cce02da3a6b0e03539f63194a95b9d76d9e"
  ],
  [
    "0001796209",
    "051e00a50e52ae900e7d24769f58272fb7548294",
    "32d9655b9e6d7ef4ae04f93afeaebe3413f772b3d63d8c3a11cf47dc0949e444",
    "3d0c3e4534c38d27ba45f73028ade0cfe50e78ce1fd25784c77a4964b3c2a684",
    662,
    "05de475871cd7164405722bcd868e82e4c63ebd8"
  ],
  [
    "0001801368",
    "414faf8f13b462a9b4a020a2771d890038dcc52b",
    "2f1bd1cbde93714b024b243fa0c7f5807ff146130ccd650c467ef7cf6c32dca5",
    "63652cb072c46c1076494af52f8432c2c29ab69e9032a5d1dbd6eb3fb3cd7e30",
    663,
    "3dc4bd90b93d9fcc3a794ea4fd4302b9e24e92ef"
  ],
  [
    "0001802665",
    "54d95423681feec32b20dbb3c890a09b39f0a173",
    "b40728dd19068eff2ec4cad5a5ab0875f8fea82ea65483b60cde7a9c89dd7236",
    "4bd09fa896faf5563c388bede137930bce52b36061f4d0ff745d71ed248c968a",
    664,
    "05e3b55ee194fcf50abd85a047beccef210e228b"
  ],
  [
    "0001810546",
    "86a0a3122316096a882dbb113f84213d8eefb5f9",
    "9bcc357117305ed49917945e4ca41bb14f53727e595ceb7a0d8b28831feb76eb",
    "08af23563a4a734c7f72de7e78eb87808c352f42fcf8801c395af054f4767d2f",
    665,
    "add5cb6a4a1199beddf454c99b410a7f385984c1"
  ],
  [
    "0001811074",
    "b2ac41b59a392613f58ffeb26d03eb072df08619",
    "2dc8eb2f32181d705f870073e3c889a56e280c7943f413e47f85ffef2e47e56b",
    "81599a986dcbcaf91d14f97b0b2f71913e1afdedb6ee2af554d8d073f2807d92",
    666,
    "23fe0830c560750756fc4357f6834b314542a29a"
  ],
  [
    "0001822993",
    "2007f7a72636f5ee3b0c917e0286d63f8937db3d",
    "15b6de5eaf55874aa8a3d3d73151022cdcfba6ccbda293741271ff864b66b204",
    "bb54568aada9936a3cbb79f4fbc952abe861380a06a168a9ec7d95646dcf93a7",
    667,
    "3e770570b47027793ed56cf585322eb86e772061"
  ],
  [
    "0001823529",
    "73a2803f1a8c25d7957d2432eb1dc31eb323d897",
    "cd6ae87a27e724d67fdb2dcb11b876ff9717f420fd00f0d497200be399e01bce",
    "b2f4e68a6d91aaa65e550eaf5751e685ad2174747b98225309ae786e59dc2113",
    668,
    "8c0a608a219b3af1f852ec423b77acd090ce5cc4"
  ],
  [
    "0001825088",
    "27942c470e84a2095819aedc73ff10c296b82164",
    "92df28dc8eb9e0923c9bf2f5147ffc4d636af68614418801ee331300217ee96b",
    "5da64c7b9d5a024faf1ca98568db4649debaae466d78962308d66a579ba1aab9",
    669,
    "7a109354c027b71f72bd617ac39438918befa2ec"
  ],
  [
    "0001832466",
    "ddb153bb8bd38f3f662624d9cb4292f5fae9182d",
    "2ec493f70b0c7e511302bfd609c81b34cf52acca0a4fa35d62c31e516b0e3914",
    "b0e3fc500ec548d5b9dbcc65042c3881b5dd2334a979313e04fe7d70d8a1814d",
    670,
    "9969ede2f9c3bc04cb0e1aa0598644a64fc45287"
  ],
  [
    "0001834622",
    "8f01d35cee84ee3b5875541629a8812ed3f28b48",
    "39bb4f7156e6b4be5601e6d5e54a86773d6e4564ca8ec8686edc82d0a9198735",
    "20a431fb27687f9aa5a0798b14d1c95436b6ea3b6fdb941c578b78d89bbd9e24",
    671,
    "24a53c1891d071b941c223ed72b6cb54fa14ee3d"
  ],
  [
    "0001837240",
    "89f0e33cd56536facb682c98b6ba1968052831c2",
    "718ac7a8622e6c2f3c4b7ed04347eeb65b54deb23e97d8765eb6287b38447cb3",
    "13296aa3ce5576b04a228deb2340fe0df8420ab6543d86054811f7cbf3450277",
    672,
    "2662dccd9dbd2ba6ff082d649fc11809be4bf41c"
  ],
  [
    "0001842022",
    "d7a3cd127da1d7b406fff0d76b57e455b0117c16",
    "fa8f15c17be58634fe980900203f97f9edc8b546f6e3c7b61aa00f83a1cf54ec",
    "1f8c6bab7e7158b8e4f977e649a9c78ab46879cbb8285e5d827a23bd27116403",
    673,
    "3523364850383bbcd739d33b6e8e338bd5ff4374"
  ],
  [
    "0001845815",
    "9f7df67fb3263362f4ce69cd9610768adc3e380e",
    "fb9a95c17c8e8ba20d5faec7810ecf99dcd5ef814757e21e5b6e6be0f9a79652",
    "eb9f824373c5227c9df970ece8f2d8d7acf8ec46058da4c5623403d296c585f3",
    674,
    "8e3d2790af6cadcb4fed1ae1cedb92bf77da30e4"
  ],
  [
    "0001852131",
    "2938823da067cd6a2c9398e88fe0ceb65999974d",
    "5c6d01d14623f6354fd187c197c9147fa756defc61f340e579359bfb7176d326",
    "f619c6bd3c9302d424a5c6fe037a7917b9c76e313c5a6797e239cf7644adf4a3",
    675,
    "fa1e31a68cbba522e7fa32e4df68e5f2b0f260eb"
  ],
  [
    "0001852244",
    "1078fc0d1204e77ab2c5bf424ecc414af0f12874",
    "3d63612439c1a8bca098d32d8c3c5a421b1329578ca68fbf656480b224a6296f",
    "94b1f40e910f707f6b83afca30c72d88aafee637f1e72ba45de2aa7ccc0a6d60",
    676,
    "7fb461d678f9a340a0d71ff787cf1fbb8aba5fc6"
  ],
  [
    "0001855612",
    "ba8cfd734b3d34d82f7f660f9e99a1b6d9584eec",
    "227a3b90c27ceaa548534f0bf2f5c3ed8140742c5ea52723185a09c3f404927e",
    "e2991bd6f0f9862eb9dfa91fae04178e0e832f7121b1a72ebff43bf1d9ff20a6",
    677,
    "893aaaa64112b9520b2b43cf90429549be73f166"
  ],
  [
    "0001856314",
    "802127112e1573fd8b1d34be96a6708f71a8d743",
    "114e3e7b1258d9c69771b3933e907c610c5e7c3f3b0dc3d0c76d81e70ce66724",
    "8987a2faca2ed7f692b622eeb414cc1318b949e8a72ffa47044ad9619e10af7c",
    678,
    "4310d052a58d6c05d1c6d4d6e78dfd4464dbcf11"
  ],
  [
    "0001856485",
    "2aeec63763fe5b7ed003023af5bbe7ebfafcc3ff",
    "55c3aeb2c20f54276eb25d792c5e40b3c55eceb815aaf2f82207ee076e4c6643",
    "922c5cdef1ca9c64dd9ea9ec8b3a6c60f63b969c255d92ce518fd118ea5a12eb",
    679,
    "66cd2cfaaf5e33c9a059ef5b40bd426da3d1020f"
  ],
  [
    "0001858681",
    "9d37ff2fec0988344a5ca7afeecda310ef451cd7",
    "51c6de412805f0c2979c2b133d5c31d83f7a8cd49d1ecc950ddcc3a6a5cb008f",
    "73febbd2057ce47c0a0b6c32238bf8b5e6374e46b0f463e972d21b94ea32ce7a",
    680,
    "e33aa9e30bf8d1ff409e571404e872baebfd160a"
  ],
  [
    "0001866175",
    "1be9e225dd46d158b88201cb29acf2c3eed9dcf8",
    "e9577e109e8edf3b8c2b0ccb962d0f108f0032f6b8777d82fc3fa799c905d4a7",
    "c0a596fa023582fdc2e5fa2dbf7f5f7e31204949d6ed6c4c311c12761ec78907",
    681,
    "8827243ad029d1d5277a74f6e78435a31cb6c2e0"
  ],
  [
    "0001868275",
    "f6c2b9cd933e30a813144f69f7662ae0c4c34396",
    "505fdbe490738cbf86fbbcb9a29ad5a8629a69aa9dfff0b048fb05b2b8937583",
    "784d1c1062e54b6f5676852a011348206eb37f72fa15e89f4499c8ba6a7930db",
    682,
    "26fc1a1409bc93a13bba56ff611e83cf194650d5"
  ],
  [
    "0001869198",
    "3e71aaf1408d1194d49922d2280b889062996975",
    "53af5c0cce34146fa54624599f45d13fc9c0ca89ae147930657e1c81a93d9880",
    "58b5e3daceb26b60bc260daf4d27a6121cc392f31e61e0edd452f6e035435571",
    683,
    "080dd7fdb46efba587072454ab3d5e160d1f9435"
  ],
  [
    "0002028336",
    "028365beadbc1b4fcaa7325be90e2461767ba521",
    "df4fe2b21e6a620d5fa4bb320cf6cd471dee6c8909eed433825c2030ddb0df2c",
    "5b680d3a69cea2e66330b1d5ddb1fb9c6d9e1acb5d9742680f00655119ec9b06",
    684,
    "a39c5567c0555da985c6e8a47f9bd0d34a9eaefb"
  ],
  [
    "0000872912",
    "9dcee9766d5db4570f632e9784fe4fa108af8bad",
    "e3b70c537f0ccd808d7e2d4504d96105ea5672fa9f8aa323fcc50df282a71613",
    "9090a77c06078624ca2aee2475976c35796d0267ae1861bddb1f6d934f9c0a3d",
    685,
    "e6593cb965e62961feb031a53bffb39ca72dd20f"
  ],
  [
    "0000895728",
    "b0ecb5a7f00e2d378aba4c6168976151b9928006",
    "c578ad213c7b45d9e44980c1f41e92c0fcfbfa9daaa79d40d56905d712d92c9c",
    "1978ee621ccec80d755ccc70d6730871e91a0b4c23c3686590f12728e776b3f4",
    686,
    "310dba5516fdf25fd0172979885fca7b912aafcd"
  ],
  [
    "0000913290",
    "9f7278302700a229bd26aa71f28d9d0f45f7ee41",
    "20af9f1164a69d0d04b8b2a43d1ee160ad7aad0497a1b2c52458694ae58e33ee",
    "dc2e8f60560a1a1e431321a5026c00471ff7fa21e75ec44fcb0cd7a3359a7d9f",
    687,
    "b7512504ca0a7e12ec43b3df8d296c750e52a1a8"
  ],
  [
    "0000937966",
    "f701ee2dfb26dfd0deb10382cd60b3cd89759f12",
    "f370e88056ca76c069ef82f8c1bfc7de7448d0132bb8fca69f6519651f83f689",
    "cc96145c909eb2a4cc2bd7b6effaa88259851c8213886248f5f99f05e3fe35fc",
    688,
    "a4bb1fdddd5dc4fc0bdf855d9dedffa1a9aab7f8"
  ],
  [
    "0001001085",
    "44768a2a981a5e8752791038b994eaf830b4acda",
    "9cfc003d156fb26231aec9ddf2bcc38845355c1568ae56301631ffaa6c3a5e62",
    "e089a49f126c4a4c8385738afb190f8986d70ca6b74dab9e1d119b87fa9020a4",
    689,
    "c0388a1e5022c3b353d00b6f76dabb92e34f4f7e"
  ],
  [
    "0001030894",
    "b6b611005367c6e9a187361b8d5dbe9812f43bec",
    "684802d07e7a1c1313655d1c36f5a7c585eb5b69eb31d03cc3bcaeb1af9730e8",
    "5a77b4107c09c035cdf1e837f4192af7d59c1edfdd0bdd651bd08a9438a3abc5",
    690,
    "32279ef6b094c651ee809df2682e4833bf054b3c"
  ],
  [
    "0001061630",
    "0d080c452bcd6fbc8df8bc3a8bfa74ae5ac6fb8a",
    "eceeb7278935d1fb44e5300c80f0a7a8f4c3a3321b886fefcf1615612c2999b6",
    "fd98a306555d1a93b537085a1a0c5554ae94b8316986d1064d1e9b39ef403562",
    691,
    "577d2767e005614382cb2a2c8938932dc4e5f61b"
  ],
  [
    "0001065059",
    "3abed89bd514ae60e2a994cb225792ca917332eb",
    "4288168168de0e27b8786f302fb12544389f93d597138428a7995fef94d3924c",
    "9cc0bbfc737b2e8b42ef725b78d004053e309c2eb5cfb5a400790686d0753921",
    692,
    "7023a783b02f394371cec27aeed4850cfc431254"
  ],
  [
    "0001065696",
    "c79107846524e5592bc3908a328a4c74717cd76a",
    "15ae83eb94f1d2b6564579141e5ba13c7f490a6a175ded218974a6cab2793b75",
    "f84de9386cc25707745e2c8d7fbbb231437d6c0d469feb5414d57149fcd01377",
    693,
    "d1eaba8765c9a500ae11dfde4d44b108d21c7878"
  ],
  [
    "0001067294",
    "c2c5a27e65e130c0b4ec21b5639fa9e2540393da",
    "ed239d3c6dc915a6eb62c8c8f8031d82f5fd8a7e96b2e735303947686ec73cca",
    "d2bdc796cf771d999a7690a1c582868caf69ddf23c06a58b24a6da075b2b23cf",
    694,
    "73445d5b6304b003d66037d502374e863216ecc1"
  ],
  [
    "0001067983",
    "1f3b2cc645ac7fc857f8a03d2b575594dad3d8e7",
    "92f49b82d3f68d792f0ab9bed9aec16e0d06780e55325f99b629c7d17df050f4",
    "e13287d372b528fef3dd743491ed10cff45a4abbff381e2c080c26d41571dd66",
    695,
    "7a1e3540a1804fb04d2b94f57e0016a95ff7391f"
  ],
  [
    "0001070423",
    "7593bc7b16309086d179f91f4191eabb00068f9e",
    "6298c27963ca99fde3ac3ccaf88e2b2925c1eb32f2293e34f0ba66e912564035",
    "ffbbc6de48225b5f6b0cb6148b1f0fe8f16f87f21da147f62aee694a0b512f9b",
    696,
    "caeed885cc775185afe054c2dc789353feb95daf"
  ],
  [
    "0001075531",
    "75c6fb386fbd2e5432f197950ebf702e7525bd2f",
    "87d0a583ef7ccad8d8aeb8a29e4bd8cb8e91997a82daab8e2ee0d064d580b773",
    "9a398a8f21f84f5c2f5a61ca62308cf959eff5618ecc92c56fac147eb318ad9c",
    697,
    "58593ab5d51fa306957a0e04ab3ed975c7f2bec8"
  ],
  [
    "0001077183",
    "2baa8a3215eb04b64c0caeed6789b46db13875e7",
    "855c71be99e8f46cd24522bc6d136d3fbba82358f83d622b6c26e4d6a98918c2",
    "915b6a6a3282b2e53b76b28aeb15d3f2b03f487c769bf90b9020efbea1cc56cd",
    698,
    "7745092b3ea1140fe484c8e1614ed180033275cc"
  ],
  [
    "0001080014",
    "fb4d199b2bcb321ec475e15baba4594b469b57a0",
    "43125a35d7ea59d49a4304afb8bd19912cbf771523dc43c4d522093817482511",
    "b397b3dfef9ec755161e54d92c0220cad9e098641cfee1cd259f4076267ac510",
    699,
    "d0720ac84a68150c85a70c372370cde7147e2a9f"
  ],
  [
    "0001083446",
    "aa1b4de6beb2750e7804ac430d488e9fd890d00b",
    "cbe0508f910de0780d5295139479e870f066465130c1ebd6d87eb6b7c9cc13e2",
    "8bd05d918c88cd95216d719db6145a8d652e7a8572ac1363cbb1ac8af5914e10",
    700,
    "d6bad489e43dc6eb29d560b38a5104fc42f71869"
  ],
  [
    "0001094285",
    "fe341998f10ba77432f708aa6b6dc82f05c3eca2",
    "b4d7b940611a1fd4a0ca24950c8c95e0b6aa94a4d2ed6cb3260e893d62708f66",
    "14bfe7f0c2872f713bd6be02717e83d7f5658b31102f5220b0eb71f263098a40",
    701,
    "8726f32517e317a020d37db759bb6baa954a5107"
  ],
  [
    "0001095073",
    "0e2454ef889f72a191d0877352d36812ae267980",
    "1b0e98801d5bfbb5099411f0cdf67f1ef2b9ed554092bc78f3eac00e84b51af4",
    "31f685d7b39b323223085033c52d139fb95b97f2780db69c9702034688e8252a",
    702,
    "cc0dff3ccddbba9df77830d8a232bdc27af12351"
  ],
  [
    "0001097149",
    "41936a5a33fe7a3201b1cefaaf1b91d69de97642",
    "853fd3bfd24464cbd3403890a9e3954e9e958ed744ad148932e062f9925d2541",
    "877f75206de081cf996bb191914e595c489905557b1942feeb1b92b865c82740",
    703,
    "aaebb228819380d3bb43fc2ec9c3ec482d33685d"
  ],
  [
    "0001099219",
    "42f16d00b6ed396f4dc62b7181f90940b1df5bc9",
    "3518afe1766f54000c6dfdd444669c16de4db06ff74f4196cc263c9858a88195",
    "868d609f252b99430ded29663f8103323c6e0e9e0671f9c346372f529273b997",
    704,
    "5c52c9331c4949e3ce3b22a42a743370ae9f4e8e"
  ],
  [
    "0001101215",
    "fc56c7b148c0b5ef21b913a0d6538a657b085b22",
    "150acca2ddc2dedf4c5c2caa58122828a995a7f6cdb8992ade3d40b619cc016f",
    "7649682293c0ce2d19c2ed446b64a2b52a1a2bcdf5289baa47564e376e109ea5",
    705,
    "7b73a2016ee8e2e5ee3051b502fed46c1d616f41"
  ],
  [
    "0001101239",
    "0966caf16104a149064755dab678452f4680de11",
    "439cd5682f0aa815691a1575e8a8ac0711bf3faadcb692feaa7da1eb88f6f9fc",
    "f1fc9e41b86aa678f8052f2a3712705b311cc3ee69ecee7e80afd26fa282e1a5",
    706,
    "d3f4588494aeb8b558119a86f47a837d33fc909a"
  ],
  [
    "0001107843",
    "2c41b4bc3466b4a566431a938e22d5c6d126763d",
    "7458e40630c0bd58a96230145d7ac49a5d4e68371813b812632ae7de799a8577",
    "7bf11529b2053dfabe4cb513f5962fce93188ae4153385cf5a903be119914f50",
    707,
    "a1272dfad9d747b37bc898defb36c634a6540459"
  ],
  [
    "0001110646",
    "10b09b62e9fc6e445d7bccda4c8d2c0660d54af4",
    "307c942156cd6c4a06772e6f8dcfd4c1fb29a59dcad855136b5adf65d06e4cfb",
    "f811bfb3fbfcb62152efe1f43aeec8750c10575e1f6e44ce0933c618f1ac9ddc",
    708,
    "c5f2f61f218fa173db80ffeedcdb2e333fcdb670"
  ],
  [
    "0001110803",
    "bbf83e2fc25a065be870bd22688085915c629f42",
    "22bc1599cd9b3fabe6a823233a014e2015ff66deb2f6de4cd30daa87fd4b6ddf",
    "0c7bfb4af53f5b8868e1eb6ba1e87418f2b24106769cb9180e5b395afca285eb",
    709,
    "0215ddcbb3bce7271cd874c215d710cbba178979"
  ],
  [
    "0001121788",
    "7679ca1a8f0b4ad2db404e0146446179c086bb32",
    "eea95b8ede16e442565307479d198274c49b6891278446fccb968c3e16d75232",
    "56f4f68151d4f92c8474f64ef3004f050670a7264fe30f11343a6ab5ed05330d",
    710,
    "cddfe38b0549d360a6efc603c5a371b8f33e21bc"
  ],
  [
    "0001122411",
    "0cc7999334288a21fdfadb44deee5453067e0505",
    "84690c1341637c5efc3de9dcef1d9f299bc5f5d71d958ef26d6773385493599f",
    "514d671d9443923f3b20d6f74651a5d88d871664cd1512221a10d7786293d212",
    711,
    "4a50dc5bfe6996932a1c2d753568911e638873d0"
  ],
  [
    "0001124198",
    "6c9475805996d72462a25877b409d6d7e130afef",
    "758561c31fffff90952d07d147f8bb9df1f3b3b8dca0b69b0ef1d3ad0b5573b0",
    "6364c1448683c83add49f0aa01846771773268b7a3c78148620df6755ac780cb",
    712,
    "027c3d565e2d55e76dde7681e75e16f6311f528a"
  ],
  [
    "0001130310",
    "3f69ff251d27fbc9f21d34c99bef70436becba70",
    "0e63b679bfda45461c6640330430680023b7614a47759a7bba72a1b430a27766",
    "1359398f1b68b0517f56f264a010169ab9e71c2f1314da348f5a710c9e6f6771",
    713,
    "81cdb5a3e57979121db24d28254ed3fbe33e06a2"
  ],
  [
    "0001130464",
    "d65e69de967fa6b8f5c7553588fe43c759bfe745",
    "fdc48931224ad115132a627748bad40aac9cae8582def66951d17fa765b2c30f",
    "b72b6401b8573e519d9ef2ba99ee4e22057628bdf404e692c8f08012a776128e",
    714,
    "f14f8c46ba505d0a654e9840ce03ac3f5c2130c6"
  ],
  [
    "0001137789",
    "06e8e31d1a07ed44a52664a0ad6e0bfe0c21c9df",
    "480c8ad1b6a409e4ae6b019ca8163953fbc2f7d333559d19df594a90304ca141",
    "216ae861f50410d05895ae7f772d7e52c1aa0c04dd06f7039e2087961fda0457",
    715,
    "c3a4bd427b0a7e3878798e2c132f696edaf4fba7"
  ],
  [
    "0001140536",
    "5216de330b3a135e067a9c183c6e5a259d06abcc",
    "f33244994d44ef2ed6a95a4ac831498eb8ab536d9b9f7d3964cae718709560a8",
    "a6d11f10b5aad2cca960e69a0d6a8cd8353520dd5d3dd2127972d48302f4060e",
    716,
    "bc31fb2b6deb33a3bc3dfbd6ab6e92fbe4fe22b8"
  ],
  [
    "0001142417",
    "94ee2a38539cf409ffc3a2bc1bb5fc522897f462",
    "f7f0b151b0001688d0f7b261efce1d53de44857609c649e2236bba8e348869bd",
    "519e0646ac6443ce163f33523e8b30e12eaab7e462820219d2c22317f36b967a",
    717,
    "27ec8c0084422c3fb5eb2e4d406f8998d0df1ade"
  ],
  [
    "0001145197",
    "4241bad5fa989fe06f503c5ad3e215463a89dcc9",
    "f526d23b12ff7cc84b7f64e287db4487f90ed946a266c9d71b90d61cb61a0d1d",
    "b93d5d3d0f7370fb787f6f8d88452dc878563bacb1211b379a6fb6a830da1e3e",
    718,
    "61f45624bbf4117876d94f3a11ccfceb7bd14ab0"
  ],
  [
    "0001159036",
    "b9e2c95ae7b4ddfab8f5d2bcb96c516620266aad",
    "5b982e4c86a703a0fc779227d3152a0f5d32f92eb9a8cca18d44adbe0b9b4665",
    "87de0e0560a1b183f39135a5ad0e3a3e1c527d331b6c74044e906b3da4aa9d3a",
    719,
    "34d7a934205fdd4c45df668d27a165c86922e202"
  ],
  [
    "0001169770",
    "d8203d2f1087866a5f7c69face4d4c12ac692123",
    "a6208c7922a9a4b6ae879a148f359e8b26e000dffd1d29c9e46e244ce7ee54b7",
    "bfa26e48f1153cea80f23e4f98fb6ff6286f8531d0be05f68abbd86f5d2392a2",
    720,
    "0f05316d132fc1202f2c87c87d4381998c1efb6d"
  ]
];
const ok=(x,why)=>{if(!x) throw Error(why);};
function date(s) {
  if(typeof s!=="string" || !/^\d{4}-\d\d-\d\d$/.test(s)) return false;
  const t=Date.parse(s);
  return Number.isFinite(t) && new Date(t).toISOString().slice(0,10)===s;
}


const directoryPin={blob:"2c652a3b5df8ce7f042d78b854cd3ad1f004e081",sha256:"0033713e7ea05deac80c2714142749f5b7d67a71e887a2e1eb5d84c0d4b7c2fa",
  retrieved:"2026-12-30T02:40:09.959241+00:00",associations:7596,issuers:6019};
function directory(io){
  const raw=io.read("CapitalSignal/data/fundamentals/sec_listed_universe.json");
  ok(io.sha(raw)===directoryPin.sha256,"directory pin");
  const d=JSON.parse(io.text(raw)),ids=new Set(d.securities.map(x=>x.cik));
  ok(d.retrieved_at===directoryPin.retrieved && d.securities.length===directoryPin.associations &&
    ids.size===directoryPin.issuers,"directory denominator");
  return ids;
}
export function calculate(d,cache){
  const b=prior(d,cache);
  for(const row of b.metrics)row.key[6]=row.formula_version=version;
  return b;
}
// Keep rank continuity even when a cache refresh changes the sorting order.
// Reopened issuers supersede the earlier review for this definition only.
// Directory membership is a coverage test, never an as-of data source.
export function select(io,census,issuers,quarantined){
  const byId=new Map(issuers.map(x=>[x.cik,x]));
  const rejected=new Set(quarantined.map(x=>x.cik));
  const selected=[],index=[];
  ok(census.length===facts.length && byId.size===issuers.length && rejected.size===quarantined.length &&
    byId.size+rejected.size===census.length,"review population");
  for(const [i,c] of census.entries()){
    const b=byId.get(c.cik),[id,git,,,rank,old]=facts[i];
    ok(id===c.cik && rank===c.rank && c.changed===(git!==old) && !!b!==rejected.has(id),"review identity");
    if(!b){index.push({cik:id,rank,status:"quarantined",numeric:0});continue;}
    const numeric=b.metrics.filter(r=>r.review_value!==null);
    ok(b.metrics.length===35 && new Set(b.metrics.map(r=>JSON.stringify(r.key))).size===35 &&
      b.metrics.every((r,j)=>r.cik===id && !r.exportable && r.value===null && r.formula_version===version &&
        (r.reason?r.review_value===null && !b.dependencies[j].availability:
        Number.isFinite(r.review_value) && b.dependencies[j].availability?.last_input_filed_on<=vintage)),
      "review slots");
    const ready=numeric.length===35;
    const bytes=JSON.stringify(b)+"\n";
    if(ready)selected.push(bytes);
    index.push({cik:id,rank,status:ready?"full_cash_review":"partial_cash_review",
      numeric:numeric.length,sha256:io.sha(bytes)});
  }
  return {index,full_issuers:selected.length,full_sha256:io.sha(selected.join("")),approved:false};
}
function build(io,selected) {
  const listed=directory(io);
  const issuers=[],quarantined=[],census=[];
  ok(files.length===64 && facts.length===64 && new Set(facts.map(x=>x[0])).size===64,"denominator");
  for(const [i,file] of files.entries()){
    if(selected && !selected.has(facts[i][0]))continue;
    const raw=io.read("CapitalSignal/data/fundamentals/read_projection/"+file);
    ok(io.sha(raw)===file.slice(11,-5),"projection digest");
    const d=JSON.parse(io.text(raw));
    ok(d.issuer.cik===file.slice(0,10) && d.as_of===vintage && d.generation.normalization_version==="3.0"
      && d.generation.source_revision==="a2b617cdfd686b9ca6730324fb89acb01d715962","generation");
    const [cik,current,packed,decoded,rank,old]=facts[i];
    ok(rank===scope.start+i && current!==old && (i===0 || scope.byte_deltas[i-1]>scope.byte_deltas[i] ||
      scope.byte_deltas[i-1]===scope.byte_deltas[i] && facts[i-1][0]<cik),"delta rank");
    const gzip=io.read("CapitalSignal/data/fundamentals/companyfacts/"+cik+".json.gz");
    ok(io.sha(gzip)===packed,"cache digest");
    const json=io.unpack(gzip);
    ok(io.sha(json)===decoded,"cache bytes");
    const cache=JSON.parse(json);
    ok(cache.cik===cik && cik===d.issuer.cik && cache.source_url===d.issuer.companyfacts_url,"source");
    const errors=[];
    const periods=[d.views.annual.statement_history.periods,d.views.quarterly.statement_history.periods];
    const fact_count=Object.values(cache.fields).reduce((n,list)=>n+list.length,0);
    census.push({rank,reopened:rank<scope.start,changed:current!==old,cik,fact_count,listed_as_of_directory:listed.has(cik),period_counts:periods.map(x=>x.length)});

    for(const [metric,series] of Object.entries(cache.fields)) for(const [j,r] of series.entries()){
      if(!date(r.filed) || r.filed<=vintage && (!date(r.end) || r.end>r.filed || (r.start && (!date(r.start)||r.start>r.end))))
        errors.push({metric,ordinal:j+1,accession:r.accn,end:r.end,filed:r.filed});
    }
    if(errors.length){
      quarantined.push({cik,errors,reason:"invalid_period_chronology",admitted:0,exportable:false});
      continue;
    }
    if(periods.some(xs=>!xs.length || xs.length>8 || xs.some((s,i)=>!date(s) || s>vintage || i && s>=xs[i-1]))){
      quarantined.push({cik,periods,reason:"incomplete_or_invalid_period_axis",admitted:0,exportable:false});
      continue;
    }
    // A stale 20-F-only axis can look like a quarterly series of year ends.
    if(periods[1][0]<"2026-01-01" || !d.views.quarterly.statement_history.sources.some(t=>t[2]==="10-Q")){
      quarantined.push({cik,periods,reason:"no_current_us_quarter",admitted:0,exportable:false});
      continue;
    }
    if(!listed.has(cik)){
      quarantined.push({cik,periods,reason:"outside_current_directory",admitted:0,exportable:false});
      continue;
    }
    const b=calculate(d,cache);
    for(const row of b.metrics) {
      ok(row.value===null && !row.exportable && (row.review_value===null)===!!row.reason,"leak");
      if(!row.reason) for(const id of row.input_ids){
        const s=b.evidence[id],r=cache.fields[s.cache_metric][s.cache_ordinal-1];
        ok(visible(r) && !s.conflict && !s.revenueRivals.length,"unsafe source");
      }
    }
    issuers.push(b);
  }
  if(selected){
    ok(!quarantined.length && issuers.length===selected.size,"partial cohort");
    return issuers;
  }
  return {revision,version,vintage,scope,review:select(io,census,issuers,quarantined),directoryPin,census,files,facts,catalog:{...catalog,
    cagr_path:"Require all fiscal points positive. Hold crossing and zero paths separately even if both endpoints are positive. No interpolation.",
    comparison:"Quarterly YoY needs four successive fiscal steps of 84 to 98 days without gaps, one annual boundary and matched cash and capex windows. The later directory is only a coverage filter.",
    availability:"Latest official filing day of exact selected inputs. No inference of time of day, historical availability of this cache, or consensus.",
    history:"Evaluate only real available periods. CAGR needs n + 1 annual anchors, TTM needs four quarters and TTM YoY eight. Missing windows stay null.",
    source:"Index 9 overrides issuer URL. No non-Companyfacts exact mappings. Frame only from cache.",
    bridge:"Prior FY plus current YTD less corresponding prior YTD or full FY. Require strip equality, period alignment and matched cash/capex accessions.",
    vintage:"10-K/Q or amendment filed no later than the pinned cutoff, valid duration, us-gaap USD and accession. Hold other forms, conflicting revenue definitions or later available inconsistent comparatives."},
    issuers,quarantined,admitted:0,approved:false,exportable:false};
}

export function prepare(io){return build(io,null);}

// One complete period axis per packet. Issuers may recur, metric keys may not.
const plan={
  "annual1": [
    [
      "0001834622",
      671,
      "49c154a07017bc97cf2bd8e01df46355202468966fec5b9b01fe529979c27639"
    ],
    [
      "0001852244",
      676,
      "c47b35a57eac0aa273eef28477c4c1b0bef9dfc4541f6102de5766a9d1883e20"
    ],
    [
      "0001065059",
      692,
      "7b9be98dce9cfec492ef312c65448dda94b4d9962e77c02b138423b2731dd7da"
    ],
    [
      "0001097149",
      703,
      "634f6e131eec4bf837129b13c2d45c9b86cd2cf8a707d35348ed3b5420a08cbd"
    ]
  ],
  "annual2": [
    [
      "0001107843",
      707,
      "1d43faa2ca992f5cc6af54884e30ab59f1683bd843b33c39308e34a904ab19d7"
    ],
    [
      "0001142417",
      717,
      "d2f59be0918ec85071d9f3c989bb68c17adf8d32ed644208e401f08fab585638"
    ],
    [
      "0001159036",
      719,
      "f0ec7eb138e21ac6fd061644b72f77f8962157b34deb0ea971c2e20746a34008"
    ]
  ],
  "quarterly1": [
    [
      "0001793659",
      659,
      "8dbfadc00ee5d45c432180580339b96f7251b3bc579af1cd53ef2002416fbadd"
    ],
    [
      "0001794669",
      661,
      "04b4b38694ddbefb49b79bc79585a813e743d827a5bdc93aac3b15101026e733"
    ],
    [
      "0001796209",
      662,
      "a352335545f196f060491430ac232280b24141264bd058bbae8160bb100afb56"
    ],
    [
      "0001834622",
      671,
      "49c154a07017bc97cf2bd8e01df46355202468966fec5b9b01fe529979c27639"
    ]
  ],
  "quarterly2": [
    [
      "0001852244",
      676,
      "c47b35a57eac0aa273eef28477c4c1b0bef9dfc4541f6102de5766a9d1883e20"
    ],
    [
      "0001080014",
      699,
      "124f8fa333f86ecb38af8ae47b11ee281a8309727e479bfe8b3fd6aa85f9438e"
    ],
    [
      "0001083446",
      700,
      "7f43ee27571dbfd508fddf14a636f7b822675251f0acf3a20d2a1f1a6a2d317a"
    ],
    [
      "0001094285",
      701,
      "1f57839f912dcab3b43fdbb0f18c743f338787d16bb17dc005d6945a4f5b0512"
    ]
  ],
  "quarterly3": [
    [
      "0001097149",
      703,
      "634f6e131eec4bf837129b13c2d45c9b86cd2cf8a707d35348ed3b5420a08cbd"
    ],
    [
      "0001107843",
      707,
      "1d43faa2ca992f5cc6af54884e30ab59f1683bd843b33c39308e34a904ab19d7"
    ],
    [
      "0001110803",
      709,
      "f5a25f81176f3a75f282b72b3c84212ef3ff2ef878d6d27d556c9bccd8d9c613"
    ],
    [
      "0001121788",
      710,
      "42d4e573da3dc3034ead70b5e41e993c345d168b102013c9b6f05f95b89e6fa6"
    ]
  ],
  "quarterly4": [
    [
      "0001142417",
      717,
      "d2f59be0918ec85071d9f3c989bb68c17adf8d32ed644208e401f08fab585638"
    ],
    [
      "0001159036",
      719,
      "f0ec7eb138e21ac6fd061644b72f77f8962157b34deb0ea971c2e20746a34008"
    ]
  ],
  "ttm1": [
    [
      "0001793659",
      659,
      "8dbfadc00ee5d45c432180580339b96f7251b3bc579af1cd53ef2002416fbadd"
    ],
    [
      "0001796209",
      662,
      "a352335545f196f060491430ac232280b24141264bd058bbae8160bb100afb56"
    ],
    [
      "0001832466",
      670,
      "f0c7c8f53be75d6630ca97e42bdbb8d3c2712ca6fab18ee0adb6d9999305bb9e"
    ],
    [
      "0001834622",
      671,
      "49c154a07017bc97cf2bd8e01df46355202468966fec5b9b01fe529979c27639"
    ]
  ],
  "ttm2": [
    [
      "0001842022",
      673,
      "1e2dacba929982458c592fdbfeae49d955bef7c65fe6d9ceace9114364b7ebb5"
    ],
    [
      "0001852244",
      676,
      "c47b35a57eac0aa273eef28477c4c1b0bef9dfc4541f6102de5766a9d1883e20"
    ],
    [
      "0001856314",
      678,
      "c97a96328c4fb8c6e66a8664702fc9684616b1f249d8406567c198a9389b6599"
    ],
    [
      "0001067294",
      694,
      "fbaad3c3be1dcc7cde00231939f5701b75287bad00b45f602be27728d32687ff"
    ]
  ],
  "ttm3": [
    [
      "0001067983",
      695,
      "42edb044eef40af8976d3046f14bb70c3e6cae3d62b294fba3db7da0eed748e7"
    ],
    [
      "0001070423",
      696,
      "6a67174cd4b336908a4da0b83862ac5873f95920eb946995091bf21334c8b5ae"
    ],
    [
      "0001075531",
      697,
      "ac3cf5b95fa3cc1b0e442b1acc4d1d3b48c3c18824c778e0001a671dc19bc585"
    ],
    [
      "0001080014",
      699,
      "124f8fa333f86ecb38af8ae47b11ee281a8309727e479bfe8b3fd6aa85f9438e"
    ]
  ],
  "ttm4": [
    [
      "0001094285",
      701,
      "1f57839f912dcab3b43fdbb0f18c743f338787d16bb17dc005d6945a4f5b0512"
    ],
    [
      "0001097149",
      703,
      "634f6e131eec4bf837129b13c2d45c9b86cd2cf8a707d35348ed3b5420a08cbd"
    ],
    [
      "0001107843",
      707,
      "1d43faa2ca992f5cc6af54884e30ab59f1683bd843b33c39308e34a904ab19d7"
    ],
    [
      "0001110803",
      709,
      "f5a25f81176f3a75f282b72b3c84212ef3ff2ef878d6d27d556c9bccd8d9c613"
    ]
  ],
  "ttm5": [
    [
      "0001121788",
      710,
      "42d4e573da3dc3034ead70b5e41e993c345d168b102013c9b6f05f95b89e6fa6"
    ],
    [
      "0001142417",
      717,
      "d2f59be0918ec85071d9f3c989bb68c17adf8d32ed644208e401f08fab585638"
    ],
    [
      "0001145197",
      718,
      "b377a5d3c5fba547482cbd677c06035f16742a065f8926c7a9e16fefa95c448f"
    ],
    [
      "0001159036",
      719,
      "f0ec7eb138e21ac6fd061644b72f77f8962157b34deb0ea971c2e20746a34008"
    ]
  ],
  "ttm6": [
    [
      "0001169770",
      720,
      "d516b8f943113a642999c115e8bc128a2b556b2a538c78f3ad8e9fefb2847259"
    ]
  ]
};
const sizes={annual:17,quarterly:12,ttm:6};
const pins={
  "annual1": "e83b94e56a7ee01f82ef43d6ffe89c8914c2e59cfae4d88192851815156870b2",
  "annual2": "561f32b9a9ed29637133257cc73473ca646e34b995c9a2d9ae1dd8221c36652e",
  "quarterly1": "573df4033150de203450dae72d62730a285847aa3d89f9ffad1fb0d47d6b5871",
  "quarterly2": "f6c2d6e8f120f9bf01917434642c723951c75547406098787ba364b70db2089b",
  "quarterly3": "e02e4ae1eae09cf211624b2736e51cf2bfa79c03ec1824f803d4796b32fa404f",
  "quarterly4": "1607331d455b710e7d221c15a89f1916fbac8198c1edb5064f254c0e0ca2c7dd",
  "ttm1": "136c72ba022a2477332fe3b66b710d9c1177af26ae0a8e7dfe0cc95f6f279939",
  "ttm2": "921f3ce800b869ff27345799cd9c485f7d7e466d14397307e142002a06286f17",
  "ttm3": "c01e76801f577c0c8900b8763b0dfc0c0af91aab7042b3ca5ab76186b896347e",
  "ttm4": "6cd8c39983524d0f5a4a4d3e4ec0261df167675ebdff6156f03329f5e9ecebeb",
  "ttm5": "8cb5591e795599f2bd84059ac7e492cf51112dffb3ad49f324e69b7aad8fc979",
  "ttm6": "e67724312ac38b0dd37c8903e7a7819927af3cf957d58d4fe9ab0b0cf55ce570"
};
function selection(group){
  ok(typeof group==="string" && Object.hasOwn(plan,group),"group");
  return plan[group];
}

export function packet(io,group,issuers){
  const selected=selection(group),type=group.replace(/\d+$/,"");
  ok(selected.length===issuers.length && selected.length<=4,"count");
  const packets=issuers.map((x,i)=>{
    const [cik,rank,pin]=selected[i],j=rank-scope.start;
    ok(x.cik===cik && facts[j][0]===cik && facts[j][4]===rank &&
      io.sha(JSON.stringify(x)+"\n")===pin,"identity");
    const ids=new Set(),links=new Set(),cells=[],keys=new Set();
    for(const [n,row] of x.metrics.entries()){
      if(row.period_type!==type)continue;
      const dependency=x.dependencies[n];
      ok(row.cik===cik && row.formula_version===version && !row.reason && !row.exportable &&
        row.status==="source_review" && row.value===null && Number.isFinite(row.review_value) &&
        dependency.metric_index===n && dependency.availability?.last_input_filed_on<=vintage,"eligibility");
      keys.add(row.metric+"/"+row.calculation);
      row.input_ids.forEach(id=>ids.add(id));
      for(const k of row.bridge_ids??[]){
        const b=x.bridges[k];
        ok(!b.reason && Number.isFinite(b.amount),"bridge");
        links.add(k);
        b.ids.forEach(id=>ids.add(id));
      }
      cells.push({row,dependency});
    }
    ok(keys.size===sizes[type] && cells.length===keys.size && links.size===(type==="ttm"?4:0),"slots");
    const evidence=Object.fromEntries([...ids].map(id=>{
      const r=x.evidence[id];
      ok(r.cik===cik && r.cache_ordinal>0 && !r.mapping_hold && !r.conflict && !r.rivals.length &&
        !r.revenueRivals.length && r.filed<=vintage,"lineage");
      return [id,r];
    }));
    const windows=Object.fromEntries([...new Set(cells.flatMap(c=>c.row.windows))].map(k=>{
      ok(x.windows[k],"window");return [k,x.windows[k]];
    }));
    const annual_paths=type==="annual"?x.annual_paths:[];
    const comparisons=type==="quarterly"?x.comparisons:[];
    if(type==="annual")ok(annual_paths.length===9 && annual_paths.every(a=>!a.reason &&
      a.points.every(z=>z.usd>0 && z.ids.every(id=>evidence[id]))),"fiscal paths");
    if(type==="quarterly")ok(comparisons.length===4 && comparisons.every(c=>!c.reason &&
      c.steps.length===4),"continuity");
    return {cik,rank,pin,file:files[j],facts:facts[j],cells,evidence,windows,annual_paths,comparisons,
      bridges:Object.fromEntries([...links].map(k=>[k,x.bridges[k]]))};
  });
  return {revision,version,vintage,group,directoryPin,packets,approved:false,exportable:false,admitted:0};
}
export function replay(io,group){
  const issuers=build(io,new Set(selection(group).map(x=>x[0])));
  const data=JSON.stringify(packet(io,group,issuers))+"\n";
  ok(io.sha(data)===pins[group],"packet digest");
  return data;
}





// Full issuer groups overlap period groups. Never count both.
const full=[
  [
    "0001834622",
    671,
    "49c154a07017bc97cf2bd8e01df46355202468966fec5b9b01fe529979c27639"
  ],
  [
    "0001852244",
    676,
    "c47b35a57eac0aa273eef28477c4c1b0bef9dfc4541f6102de5766a9d1883e20"
  ],
  [
    "0001097149",
    703,
    "634f6e131eec4bf837129b13c2d45c9b86cd2cf8a707d35348ed3b5420a08cbd"
  ],
  [
    "0001107843",
    707,
    "1d43faa2ca992f5cc6af54884e30ab59f1683bd843b33c39308e34a904ab19d7"
  ],
  [
    "0001142417",
    717,
    "d2f59be0918ec85071d9f3c989bb68c17adf8d32ed644208e401f08fab585638"
  ],
  [
    "0001159036",
    719,
    "f0ec7eb138e21ac6fd061644b72f77f8962157b34deb0ea971c2e20746a34008"
  ]
];
const fullPins=[
  "bf46215f638b97b281a84ebf722990755902d8b3b3ddcdff5ac4087805343d59",
  "9bc1c999d4c4dc1ffd51e7c30ed9c77ded2367bb2ce4c30cf7e3b4fa680534d3"
];
export function complete(io,g){
  ok(typeof g==="string" && /^full[12]$/.test(g),"full group");
  const i=Number(g.at(-1))-1,expected=full.slice(i*4,i*4+4);
  const issuers=build(io,new Set(expected.map(x=>x[0])));
  const result=issuers.map((x,j)=>{
    const [cik,rank,pin]=expected[j];
    const bytes=JSON.stringify(x)+"\n";
    ok(cik===x.cik && facts[rank-scope.start][0]===cik && io.sha(bytes)===pin,"full identity");
    ok(x.metrics.length===35 && new Set(x.metrics.map(r=>JSON.stringify(r.key))).size===35 &&
      x.metrics.every((r,k)=>r.cik===cik && r.formula_version===version && !r.reason &&
        !r.exportable && r.value===null && r.status==="source_review" && Number.isFinite(r.review_value) &&
        x.dependencies[k].availability?.last_input_filed_on<=vintage),"full eligibility");
    return bytes;
  }).join("");
  ok(io.sha(result)===fullPins[i],"full digest");
  return result;
}




const priorPacked=[
  "bdb8f392bef38a0cb7714cbee0434ac4f8bba1e88c71ed378d109ab3d22cef46",
  "43807fb3ed4863e39d439d0e5e612673095bbf510636c81afb78fff1b566fc2c",
  "f7d94798132125d4e9463bbab9e67a9acddd5a09bd3ad765225167a24158a2a0",
  "6ffb5d2866bd116be246f49594e468cbd8173a3469e5cc81afa54cc90edc1f04",
  "c722aa1c5592dff6e3881b4cdcdbcb6e2fb95b4ba147d30b0c5d35546dbec20e",
  "58be699273c78e37a8e22a54a32b08c632b358cbdd6016aa945e71a526522cee",
  "6c81ff3a864dab6f39fc0b417bf98e20ff0b69670706c687103abba942f7007e",
  "505950e64f6f77d6822d95d73df1ba7eb56ae05b9a394872899a8a352fbfe8ed",
  "b9b888b0d8db9505c006efc208fb2f98b3bfc0c9f67b5e5972e585ac9f5bbfaf",
  "33ec4afdc7ec6f448ed53f1ea7443fd65dde632d5315a8d5002765c2c1d6f2fd",
  "54c6ee51be4f2e08423e440a0a96e0f3e0d6f706e7f36b64d7a9f6f850d3a529",
  "089b747b5c2ef49ba0de99ebc2dee342b36ead9e3c2f712152cee18f568d342e",
  "515bfd38bb3948fd830a3962035b9760bd998f6097ce125dcc225a9cfd7655f3",
  "28357dcd4ac0950b1a40fca61cfae1d58d9bdd3fadb0a3510940f086775885dc",
  "978dbc2bbbfddc985e66ea85b25d2a093d7e3db1b27bafd47249a429d30e1d68",
  "53f63c1d5bbb776c052a34a5f10b648336e825b4e8318373f1cb08fd82313c20",
  "9eb4a213df391598f81b0d7205222159989b9659b100a78f21e2f6d9996dc02e",
  "39e8f3cfc1b66a03966b1bc95e37d6b41dc4954b986d7bd3156dfb8bb258e9e2",
  "3411192d88e8668043e3321123033373be1f4997291e0b1cd77eb25a37c86cf3",
  "ee0308fbb042dbd4ea221b71551f9eeb0bd7f46a027d9050902269546f917d6d",
  "2a337c40ea39edd56b7081c9fa93a8f8b2d23b3fb16f4f322ce29893580a2055",
  "83f1b6b5fa76b40fc78bfd289dc9df4977d91a34023da6a2b62ab09364bc7325",
  "230831096d300610e52f6421b939b6d59e2557e11e27c3a29c94031069ebacaa",
  "75a2f7d809b6210184938777695fb8f32f2aa16fe386bbf90ba3b5fb2f67759b",
  "9ad4e21b23f70fe850053b67d46397cad9356462fec10453a7a32ac9936bbd3d",
  "1d7dfc5684f5344794dbc241f2e9b42a889c512e394c63059911ba5dcd6f95d7",
  "52b7c9a51b1087a6f055795afb371b19cd32d4a13f25aee35fde6bbb26219ea5",
  "a49de9f0b0d1f9811bc9a4c3673b3a04e4be7c43fa75c0b22b4623f3765e2a0a",
  "4284a8f0e1b424d024a7c63bcdeb02978b33913bae7d93d70f007a56cdf8cdab",
  "03f9d5de8c849c29de1d1d79253cd9ff74901b16be6fdd62a21d0267f21bd1f6",
  "c10d01afcac9ef73b65b897521884b7e35365624d85743a6e758496efe830f22",
  "252083132750a4d7148bd8ff5a777613735d6a34e9ff455aac960eaf384ee16c",
  "62dda3ac30ab079c93c376312dbae379090fefbaf2151f26f675990ec2ca9c77",
  "691b925a08a937cf193285cecf9bf908284ef0e88d3016bf7cdf8a8b92503ed5",
  "93a35cb055b88439ec5e7fd9b3216f4df284857287d0c8a4f146ab290a92db45",
  "aad7963e71c3d2aaaabc0034e52a93722beeefcc8f9f82c90dba412593b1ba78",
  "90a03c927c6130f17040c581ab8f94e98bbb6d1a285b727f429875e0733bde20",
  "bf728908bb6555ad0430f4518f9afe789dbf6f79954fb2555b2446211670edae",
  "5e9f59096b8ea0403932448e327bca07b8afc0af769b3dd08aad3dfef7282504",
  "a514810bede3c5a81a60e2c4750449f7636dea77440315accfdf097d9c0c5397",
  "22c1cdfe113b5b6782218d2932d72a2f4d5d049d0bb88479bb5fab3f7a082579",
  "e1c09e352f3520321afe0972ce863e63e2b7352bfb8582324177f0ab71bc1d5f",
  "2e854952dce3a522caaaad6da38ed62305cce98f4278775946a810dfb8603628",
  "1c5007d4b346ae1d16747923aeaca988db13c244639fb94c53db675038c4dc08",
  "bf4f9afe96cf36bc4153385d4911db007b884b8ce6ebc8461a4c11b923b143e5",
  "72e6382bcdda27308763de1f43552a7910b2be6271b50b4678942115625ad4e0",
  "e91bcf4935f91f6e41fc5eafb252f7fb27f3ffef826a5885367f38ef92c0c125",
  "2810363acaa8e8b7f8a121de8197204a28183ca4c6d251f9400b94950738b544",
  "6d9c28632a3b0afffda60ddc4491f4221dde011498a1953a95d7bb98380d8c5c",
  "55e511925444faf3f81fb0608b565b0ddf654a6c82bc86d87bb7fcc28245304a",
  "56196f59c7523ef7f23bcf0cb0fc45d869f8fb64a293baf924917a9f27c62e6f",
  "1a2135cdd51132941b3e7c941d3098fa005dfd771e6e305b3032175ccb527bdf",
  "6993c073a97499c8f5d23c905a08c8e11bbc03bfc6ad7e1d77888c6d88318721",
  "dee2e19f57fe5470ef6d8e40c6ba0d19349526039a39c81f8e7aa47740b2e645",
  "aa7e5e572ddf468a3c873aab5e0031bff3dfcfac1affa10bc4a9d6d068e3366a",
  "a6407c3eeb443fcbb619bda12ff94c92eab727af433aea3ff661c3f51088e898",
  "e73652cbda2dffb456e26c7c1453f56a12c300e8a82250193e7ef8c92f23d358",
  "d2375e4ebe49fc44663d6a51b839f6268fcc3c2274311051f558f7cce4dd24fd",
  "5bf2314df9bbee31cccd26609be26de4e86130ba5f6693e33fb60a11fa77ba19",
  "d09816cbbf76c60e45cd96dfa89438af4554e5c83e576d55ae700865396b059a",
  "e49c86e46e28b86ac8737e9eaa8ef3120535d5652e5f6a58a0ebc68721123e30",
  "fc70c313b2573a82ebe8b9cf8b3d6de78a5661561db625d2a7830b575a4fa4f9",
  "75fcded2ed0bd2c836c372947f78722bee0ffb22238fb69cfa8d7de772fab377",
  "a246eebf945cd8b8369ae23e334fcd4dbc6d50a7cd5511c830c21a2b11e574ee"
];
export function vintages(io,readOld){
  const changes=facts.map(([cik,current,packed,decoded,rank,old],i)=>{
    const file="CapitalSignal/data/fundamentals/companyfacts/"+cik+".json.gz";
    const a=readOld(file),b=io.read(file);
    ok(io.sha(a)===priorPacked[i] && io.sha(b)===packed && old!==current &&
      b.length-a.length===scope.byte_deltas[i],"vintage bytes");
    const x=JSON.parse(io.unpack(a)),y=JSON.parse(io.unpack(b));
    ok(x.cik===cik && y.cik===cik && Date.parse(x.retrieved_at)<Date.parse(y.retrieved_at) &&
      [x,y].every(z=>/^[a-f0-9]{64}$/.test(z.source_sha256)),"vintage source");
    const changed=x.source_sha256!==y.source_sha256;
    ok(JSON.stringify({...x,retrieved_at:y.retrieved_at,source_sha256:y.source_sha256})===JSON.stringify(y),"fact drift");
    return {rank,cik,old,current,prior_packed:priorPacked[i],packed,decoded,delta:b.length-a.length,
      retrieved:[x.retrieved_at,y.retrieved_at],upstream:[x.source_sha256,y.source_sha256],
      status:changed?"upstream_digest_review":"retrieval_only",admitted:0};
  });
  return {revision,previous:"4230b703c6dd5e18a73adee7acf3ed3c94a9ca52",version,changes,approved:false,admitted:0};
}


