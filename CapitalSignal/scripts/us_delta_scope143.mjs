// US-only supplementary cache cohort. Frozen equals baseline for these paths.
// Rank by signed compressed size delta descending, then by CIK ascending.
import {calculate as prior,visible,bridge,availability,alignment,annualPath} from "./us_cash_scope136.mjs";
import {catalog} from "./us_cash_strip_scope121.mjs";
export {visible,bridge,availability,alignment,annualPath};
const revision="3cadf5eef95e4e955d361908477198d54aab88ac",version="cs227.us.delta.143.1",vintage="2026-12-23";
const scope={"start":577,"end":624,"denominator":862,"baseline":"b5457adbec3a48f4549bc3f2c39a6ebd20a67135","current":"d3045f58fb8f51751f544a5e166103bcbab8e00c","frozen":"fc12aa5c610192395cdedbc364d8cda94f6427a1","projection":"901e669be19f11fae4cf697639ca95f5a80cb7d5","current_denominator":2734,"prior_denominator":1872,"byte_deltas":[-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2,-2]};
const files=[
  "0001562088-f4acfea191e28db75f007fd15ee618a0126c8fd229bdacf6220d531d338431e5.json",
  "0001564902-ef3e2dc19d80fc7eb7f69d44377e825ed467332000c5688dc676d4e3ff760a9e.json",
  "0001567094-23e546be8522c47e5383ab77063c19d01bad3bdd80d6ec7b9bca0ae1e38d159c.json",
  "0001569345-28d9c05b7bcf85ed6d4522d0d16dcd2c9396c39c7a225ffaef66a43de5256c41.json",
  "0001571283-31afb755e17522534fd2b9bbe4d6429c1bc0b3752baa99014e0fc26d292882fc.json",
  "0001575515-18117f2995a15e2aa002658574a089522fede7124857fc33e3ec8d01b9e4a277.json",
  "0001575965-14494102e798cc9293532ecda91d09b9555e875775f5b11ce0736fcc5a9e7c74.json",
  "0001576018-b75263632842ed4d8f1f17f4e2de1603fcd61498f553dac1150d0c63b0229da7.json",
  "0001579091-778936b393697a3b7416ccfbffd797c3fedd4ca61dbe93f2242218d8268f91e3.json",
  "0001579241-11aebea2aa9e575738d910d54c0bce51c6c1a476c143e2764be4ac723435dc12.json",
  "0001579877-0540f431e4d47dd2035f69532511cdb71866263d4b97cd9e84b5c962d94a5d24.json",
  "0001580670-e2bd8c4f862e87b70761c3e72b4ceebb3e82a0a17da806995e82b6b3cda15b6f.json",
  "0001580905-78470c6dd014c1c1d78fdd485c79f4e92655bed5c4645a141acb04fc30c74521.json",
  "0001581068-e6bbcb55861c2a2937158a69a37dd0813ea006e9887449a76054811cc3b28649.json",
  "0001581760-f711bcf54439729829d530e9548bf001c9c9d591f33c20f89844ef238cdce781.json",
  "0001582961-a9edd694658179396013b991158268e638003fcf21f8e15972d92647041570f3.json",
  "0001585689-b2326a4d79aaf9380dfd270675b156b6111e992e2b0634931d226421ada03b8e.json",
  "0001587732-37cb11fc7d5a0d99651c4919460a2bff74894f52ccbe9964ecf2dfb6273c4d1b.json",
  "0001590714-26e767bf4cf4ceb00d72400baf0aa71e96d6feb02983a7cd75a841aab49fa882.json",
  "0001590955-e99d9b7df7570f8273e2208ef6c25d12425636317ab173e218fb3dd801647440.json",
  "0001592386-2c5b66ae424dbe25aacd56bcf1aca248dd831e19e8632ee0041494332ccf6076.json",
  "0001594805-d1b89fcf1356e64811b5672e8c8be47c061e8b36c034e13c33e6af8eb29d45de.json",
  "0001596532-45726790a73f57a12a975be9091c1a77c374e8e344d778c7166c091e6c9cc00f.json",
  "0001600033-9e8a68a20b1df2230d8b45eb160f0b3cbfa6593dfc0c909198227a4f8eb36f9e.json",
  "0001601548-963d223e13feb62d5ab309ecdce75ce350fc57e40332dd56d9e26064b699f2f4.json",
  "0001609253-cbe97534f42c18051b05444722ed0081d8326f2a04700d0eee25a179c833d419.json",
  "0001609711-ca373a663be66c464295d76df3cc272eae6271b4e92566829a8fe3133746cd2d.json",
  "0001610250-bd9160a267baa6bf2214d3c57fbea4a7a2f2789f201ddd80a23527b11b24f5db.json",
  "0001617406-dbcbb8f960324710a8b90562cdcf3b6c72d112c22b3367e5f0b60ff758f949b5.json",
  "0001622194-0c8b6b6c50004ed9b8ecec2e28cd05042d6e8c09f4052cc6506f27a39b9d3d06.json",
  "0001622536-6e21f64301bc1654ab1a3951e2632c91e9e883f8aa42b6fb67f78e9c50c6b3e3.json",
  "0001625297-2865d5cec0469fdac7d1e2be3d6b96d922cfeea0337049821fd7e88279c3a5df.json",
  "0001626115-11341cc12df165411794e93394f6f674179bcb6fffb3156164d0ef546ba54f94.json",
  "0001627475-fb25ab38e724e107fccda522e4996910a5905c11bfccb26894f4f13588a52b23.json",
  "0001637207-97bc72259b2c7b6f4fad995e30aa2310e0608c915b8b1904e2f018d414b2d2d7.json",
  "0001639300-798991a13a842bd36f8e986f18ec65680a55552c266d03a484f5f7b601d54f24.json",
  "0001639691-fa6193ffdca90d21d39efb8991dcc489ac4616596566f91495b2b067f9783ff1.json",
  "0001645590-114bb98abbe50357e0e3d0edcd7c340ddb98209fc475cade800460b61fe69275.json",
  "0001649749-386a0c7d9b60424892107b2de15d70110de21e0db706e4b9fa323eecdf34ddc4.json",
  "0001660280-531769a9bfca9057abfe08fb051b58ce7b8d80fe9e4e79c93237894157dff466.json",
  "0001662991-f0f79484e44cea7fa8849f9f98c90304b265b3c865d0912da2ef8605f58df520.json",
  "0001672013-ef37c808472782669026344bdd7ad0e38148e1c091d765d5da28c59931b3d8a1.json",
  "0001675149-ff349a42ed918d1328061dd83ffca83dcf177dcb33fcad48d133ec2810834df4.json",
  "0001677250-d38895b715f49183e46e99bfd59fbc03a14293392c8ea43c6e58867689e50980.json",
  "0001677576-b15e253fdbcc2be86527f38364112e366695e818f62d18c87b799a2159674872.json",
  "0001679788-4b3e2f0544e4ca3b59a5a67f6b998208ef445f5308b089b17bf0edf832f309bf.json",
  "0001685040-b4299eb554979b697bc9f3c49ae06354c516af17bd4507a1cbf13b0b13a725f1.json",
  "0001689796-435c1a4e128fe7c7c7d5b3d35d2e4b926bc0cf621c3eae8a2af11cd9e3cbda76.json"
];
const facts=[
  [
    "0001562088",
    "c8d769bebf48fb9dd8094ed9b6344339674e8c8a",
    "facaceb30f790e5ab11cc5b68a958dccae7962d7a8d9c01b2c7b6d813c948e09",
    "c00d9c8983358ae9dec686c29ec4dbd51c617768f6fc1a9564686dc4496d5a2a",
    577,
    "628de8970a479a4b9da1747c03398c7c67b7fde3"
  ],
  [
    "0001564902",
    "020d145173a81602487f730847b6453e56acc31b",
    "8c41b73b0d291d0f04ed6a8e84f0aaca442e162dbf616c42ee2a44cceed5e61e",
    "5c34949994d724e8e6c2e4fa3db7d5c2695457cca440459948d8afe90125742a",
    578,
    "b2494e7732a6a9eaa1f924e6777ff5cfb1e21edf"
  ],
  [
    "0001567094",
    "b10ec84ce61726e13f0256bce5526092baa320b6",
    "045fbba812e5c3f61bfbff8a70d8b0810efdbb51f89e91a89b65d5712777ba21",
    "3756546c6aa3e8e981416dbc1ff2ee32398052184db7cb6769a99507cd16a34a",
    579,
    "4aa55069a7edb4b743144ed175e6f73fe14210f2"
  ],
  [
    "0001569345",
    "52346acb451cf76fc1c53d4393ccf9b0dfd901f8",
    "dfbb50125662c5c651c3af8a348e488cfccfb7d14efc62f593fcb860c8c36500",
    "214a90a114a9cb1f2d07e467c4a34ba55cb9592bb2552412a0aff15a3956d91e",
    580,
    "77bfc3837dbcf6382dc964ae42e21bb9e0344d06"
  ],
  [
    "0001571283",
    "dc75a8bff8eeb452dade345a6f4c6375b7de821a",
    "4cd968a1bb962ae2599ef5c9e11164096dc8a301c80aad0af9b382129297b767",
    "0ac2407b683c43a71fec4208d556c50510632e129fad35ba9f451351ac43b970",
    581,
    "d9d6dc20475e058a5261c3999523d2a33bbc6c8c"
  ],
  [
    "0001575515",
    "ce3c5ee996550400ab78c025222c5cae040cada7",
    "a44d4238330d2f5dc394550c621dfb63904ce0e44d2b63042a6287f0fd0a62c1",
    "ef0695347273d0ee8eb68f9724d72059cbb6abaa871197c3a800dcc1eeab6ec4",
    582,
    "20ed83782a3205b89210cfe3224ef4d324642262"
  ],
  [
    "0001575965",
    "f6a3430f333db538dd4e1667cbe3d7a5f8e2a94e",
    "61a26249e99e61e3d5f7cde4d10b3f74b2ebe40b1a3e6fa0dffe20c6569e4568",
    "249b20d19c223554c331eaa18b210fb40496dad03a5a9fb860f9bfab87e9f8d1",
    583,
    "ee89a2155a80f0589b1ac4927036abeb6c91867a"
  ],
  [
    "0001576018",
    "000dc3c4a6129254c815222ad8aae392e88e97e5",
    "d2fa55dc8438c37fa9e8f0c7419a2bd61a1e83e3fd15445d136f35fc1ee9b7b5",
    "826bbf1f76eeccd0f755394350f022cf4497e3b188db32ee836d9f2718d59c73",
    584,
    "0ab7022559f53b59a8b9ec5ee07d01f07f9caf80"
  ],
  [
    "0001579091",
    "b74b82538288271b58d387e6591dcd7656d8f6e5",
    "4d67e48d23249425fe58fdc97f87487179b675f6442fb8a822e5ef1293ffec86",
    "bf24ce8a1e7688bcc26f7e53ebe5ca0ed3139839eaec0b0b6d3e788be99d5329",
    585,
    "23e5430c12a21b2375ceb8c8e591f3b9135cab44"
  ],
  [
    "0001579241",
    "f1df8f8ed89de1bc959e4cc2b1af5f407fcb0999",
    "c0b0dd1a1bb350b421eb4eea7f9b354150e4b0efa9a605496304956fb1410472",
    "185c422331d25bffc49b832a3e7d08620a0a8c875cade885694454cbf3b9bf29",
    586,
    "297d27611a0d0ffe28bcc00d04f02df471c0fe44"
  ],
  [
    "0001579877",
    "b35a9d0141cfad5e5f732281bca4b962fee106d6",
    "3edbf00b5dede06c3d9f72ffe378614678fd5818d238554a939715e173a40acc",
    "cd5fb3e2794e110dc7965a4db1334d471c9ec92c02b55f4eb7130c68d12fb42a",
    587,
    "579308d58a04b963d3d696b405dbdc9c2adc9a71"
  ],
  [
    "0001580670",
    "bdbcbe0c586abc04ce68acc01ff3eb80ad412eb0",
    "135fcf4df0e9967ef1958400b07034a5f1c7640c0808b75908defe3985baca24",
    "ab76a2b737f1f26c74d76400a25e0249ae446279398dce7c7bfbe2252f7ca29e",
    588,
    "0c733a34d8bc2482ffa505d53484d8887f674f29"
  ],
  [
    "0001580905",
    "8b7f7a71adf730ee8b8074a2c783b1d32ce94c2c",
    "3d3ddd94d42ad72af3fc33af837aee2d1a8f5fcd427ea88ed78fef0f30efa5ee",
    "d3c3ea7540558127e025fc692f6eabc04271b00233c63ab0e799d270aaf2a261",
    589,
    "661dae8aace35413b750cf2ba90cd9f2606a1359"
  ],
  [
    "0001581068",
    "cf948f9a1141df5bdfafa2239c6e953c14d91efc",
    "3f150ce32b76b2a86ba41bbd1cb90c628b64d39263c62247eea7054d808ad2bc",
    "382a9255a918dbabfe593d703ff7c5bb5878f0582c1c8ce7eabb520bba483756",
    590,
    "821dbc82e9f9a37c179cad8392706944f46d020a"
  ],
  [
    "0001581760",
    "3e9ba677a67de8c9366985447439fcff2a2df2db",
    "dd96cad561075a679d1bb0ac6be13817406efc2dc702ffa1dc7651cb28bea566",
    "87131ca45681800764dc6bf4e3a3994e521d17bd62d595fdec5182b6d72027b5",
    591,
    "a9ca4fd58130541ec779b283c5c9665a1aa7e861"
  ],
  [
    "0001582961",
    "17edf7bd4d1d3cee568059021f14894b5a4597d3",
    "6610f44e3b2c8fd8c68e5d71b034178650fa182b9f0c9af513674f14c9b449ef",
    "692cc3b3b14ac7cf61d82cd4e8cc5b1339c9c4de95cada3eebbae5323b7675c8",
    592,
    "90277a7bc865eaee2749a5a3b32817da160eb590"
  ],
  [
    "0001585689",
    "55e1d2d27cb0ed1117dc92e606e25e0dbf449cad",
    "2469a1f32162410386590b4d4d9785b140db9a9094039505ccb37483a2d20844",
    "c209579f8307377934beb7ec764341022b8b981664ce11c2be51454b7e3a83ae",
    593,
    "f47e00e1f3d596136a61b2cb7ec32680af7aa3fe"
  ],
  [
    "0001587732",
    "b9b0edddf4fd94e528ca5258fc7f76dacb11f496",
    "42d0814f83cee0031571ea275375399d5f945c2bdb6056a1ae1de92dbc8931c4",
    "b94dbece0f4d06e0832dd8b3eaba643714c62e66670696dc27e52b4746744bd1",
    594,
    "0a30d8aa4e378a4133dbe6150a638ded74c650e5"
  ],
  [
    "0001590714",
    "ee7d26be9995550bb8322c8f887f019500fd6f83",
    "a0ef607952c1dfa31d8ea96e9d513a70b383540c11b725753a8757a975bd4be6",
    "0a7bd8e642f4119fed6745ed384758ad5b63a931dd925a9042fcf3395493f5d6",
    595,
    "95f0b50df53143fbb88a51e9eaba5919c706668c"
  ],
  [
    "0001590955",
    "55795e853a921210e8ecd2c9633e63ea59ae1912",
    "5f48ad811fe6fe065e52852b18fded621cd50aa6cb8dc38882e6a7af55f3ca56",
    "bfe87adbc98f587901e3cd20ff34d4a89c267f16c6db50504629c85a775a1bf4",
    596,
    "7c33b3fd7c9f21d1eb8726b0248299c84ca2c275"
  ],
  [
    "0001592386",
    "8b7938062bc6b1f1449f74a195e56c6690ff28cf",
    "10baecba942ec27ee6c4966b3784323202565027c6bbaa31f7fef0364b62652c",
    "b6cd09bca0c41efb9c52cc051328960028e3c43bf8e4deaf5d9efa567875b1b9",
    597,
    "4f107a0479f865c5684dca513f2b7b5d85979041"
  ],
  [
    "0001594805",
    "db57e83a527ae6c8e1a319b2dbdae2129a665314",
    "553cccb7a126bc837ff0c9f692a45e94b063bc5e7fbd8716f4c0f1df349f6a39",
    "5d2fc6ac49ce322ab955da1bac346b31189ba6f46984426ae5b64c2da24f90ab",
    598,
    "25ecd66a070a1aec491b1137194f74af0c71b509"
  ],
  [
    "0001596532",
    "896520749fa2511418605eab2befe3f717475e96",
    "114cfabf635afb9119a50b32234a6144e921c7c278fbb67e401edcb3a4215bc3",
    "592b89c05465b69de8ea49f1ee649884cfc1d5090c139037a913a0a2ac337cb1",
    599,
    "a4e7eb79b5fb0b72973c5e27c39131f4fbed51c5"
  ],
  [
    "0001600033",
    "350d2603b43e8f35c13bd245bb6b50fe74b25296",
    "977e7bc113d470e0e9f0667806eef4bb66e5f8fcacfeb79fbcc961f00d04de10",
    "11a6bc18e8b1473a2654b7cf4d811c696ed6d4b39b23d44a403787c8987a850d",
    600,
    "507d90ec2c1bf4ea0d1c9cd2c64995cb04bed419"
  ],
  [
    "0001601548",
    "e5227442a02460dc12565ecc2c67f452f95c09d5",
    "7be2ef481e308fe60389c1f0659c1b787b9bde314ffc134fe0422ab87be9dfcd",
    "8c5fd5bdcb678caf14aa2906596867cecb7f2a0a8d57f998acee73c072bd305a",
    601,
    "a20cf3fa2405ebb8aa0f557c583c4ce7d3176ede"
  ],
  [
    "0001609253",
    "438aa9c827435a7bbfe7608a96b4e6d59876ba2c",
    "53df53cb60ae57dbded27d78472a75ee9662213dea23d728567391e566120a9b",
    "66c450668e1306ca4b6adfb2694b5b70ab3f8dc09649b28cabff67925b4300c2",
    602,
    "79b50a2bc01954213f251d7c03e04fe576062aa7"
  ],
  [
    "0001609711",
    "07f55fd0679d46d9957a588a738606d9d1bcad86",
    "705504d5dbe5819d90e1c4e45bd53e64ed1ed77e2d8fb6a9bac4a1982411486f",
    "dfacf663b9ae9ab1d829ae194f70102eae9518fc6b27e1a6de9e300f8f5f1e44",
    603,
    "3d2fc74e6563ef592d932ba0f2f2f6811e868962"
  ],
  [
    "0001610250",
    "c6c1102ba59607fb9faf2d8feea74149b5bbc3d2",
    "7f790840f77d44159ae694655de07480fce578ba19cf2dd3dfb673b1f8f25fcc",
    "28f9d358ed3c6488b89e645e58a5c1a017b62f3cc7963b1b3cd8ca9011840ee9",
    604,
    "98633ad958f73e28467ddc3e493187c888e0fd32"
  ],
  [
    "0001617406",
    "dcce45eb7b212996cc76c9440ae32b5f01d8cc8b",
    "62056ffa26e0c134bed0cda83da824e857ed8ecdbf135c90dd771651494690c7",
    "94f0a98b07bceb12ea3afeca61ab35599f744c1d37112b62de716ecb5d6c68c1",
    605,
    "aaddd9639bb90b7872b59899a4e2c0369c059792"
  ],
  [
    "0001622194",
    "1c9f45f38bf8e0ca63e96ba7319172af17fa4276",
    "37785ea346b6c01a3c8c053167384df404302de81a4ad0022023cff6462a15e7",
    "6bbba9cf11d4882bc872d7374a14829e9f9a6422cbd8703f57b750c4bdefb261",
    606,
    "8ca2db79bb37c691f7e9f1a8743d0abd2535878f"
  ],
  [
    "0001622536",
    "85906e453db8ab365485eff52ad5d8384b9e5fed",
    "14af9698859c7c9d8aff7f0a5b252cfe967b83431ecea447cc272f1e9cc4310f",
    "95fea8584aeaf98a964132e6840c1420cc85312505b8237904ecac46c0bb81e5",
    607,
    "7fc7fd133aca6d17c731ebbe9e25dc9f552146f5"
  ],
  [
    "0001625297",
    "0a7067c47472d629655b11575c0ab40bd2e5c7ee",
    "b2b7e0ed42a6043d43cfd26b89799ef9103437e0ab6a15667d96c8634ce530b7",
    "7c422bd9f401ce8b08b5aaeacb5ac04c6a9ba6ba5c42caceaffab9fe9fc3b463",
    608,
    "82774a1e272e9c24c07ffa67ca432e395ec08666"
  ],
  [
    "0001626115",
    "8496b202fa3b27380ba7cd04fd986d0e2107e791",
    "f6d955db2435d57579288ffcf6a531721a1a91f8a679b38de25539885e4b38a0",
    "b92f840a4b5eaaed2a9343fcf1da4c3a550973f5d7b6f7365b130e87e51a2f8c",
    609,
    "6e59b91483feb95870259562fa8fbecc77a3dd62"
  ],
  [
    "0001627475",
    "bd636b26857934e8b23a16e153b7cb9650bff69c",
    "8e819dee6f838a6cd400c0d17418efec65bf77f4a153a892dd6597e41baea92d",
    "15aa58f4ab306d98fba8a1bb2903e0db585ab94800059f5374e6d7100a148d75",
    610,
    "0a45e14ea56360a5f9647fb0dd7dacf89c4a43fc"
  ],
  [
    "0001637207",
    "dfe266937f90febffe5cd925907f698182e4ecf1",
    "dad69782cca58044386aa2d5c2d0bd3b77ae5d5105f359493612f2d4ce83055a",
    "e67de290b447542363bf9f49a792fddf083b5fc948edf95d66b6294f60057b96",
    611,
    "1d76e3733557d60dc98413a2fa27c696efee0797"
  ],
  [
    "0001639300",
    "80556de736d96437d0ab7b33bc572cc81a880063",
    "85c694c4b0f234878a80b2b9f70a352b6d270dfa2d6abdebb2fceab058b4a1e6",
    "2e712242388f2428df50fa9b1b19fc72142169100e0c9fa33c4e2a4b7f0aae1f",
    612,
    "812ff5a0058a44b69d0a9bdb028f30d91b49c974"
  ],
  [
    "0001639691",
    "b49b514e58f28fb0ac9bfe1f68ee5c26eb3e9c0d",
    "7423b0a9832a7f27bea0f0b5e2826f35f5f34bb12769687a4bae19c2d0a34c1b",
    "b94032c8c876a4e4d76d8b40083c0b8845cf45efa117a21ec62776fc73d56cc0",
    613,
    "7086ec041ccf5379bc8df7ae2abe19bbdac14eeb"
  ],
  [
    "0001645590",
    "447373217ce01fc910259c947e44ffbc6e8c84e4",
    "35e987c1e9353edef535fcdd3fb67e3a4ef7e76bc2a29ea110cfdd2daf106731",
    "2ff607d854090115b7c22b5192bb80e80c01bd6144d4256ea20c80e27353176e",
    614,
    "1967ebc8ea9c90786626e6ec9ed2ec9d873ba7ea"
  ],
  [
    "0001649749",
    "a0693c1145c9fbb96fad207a97a27b00a962392a",
    "e76c0db248b12a671f44b75a6df998d7eb5a55c2eb9ea7d20afe893461e5121d",
    "213e6985d1c4b28bae10de719a0824b9b73675bbb37f6f4e122d761a9306082c",
    615,
    "7784183d6d5ed8cbb4e17712d9de5d91c8ca9c96"
  ],
  [
    "0001660280",
    "544562ba1263189f6647fb3e56e992cea6f11ab9",
    "b0616e72fba5d3892eb22c5d4c5328d706dec437f1b41e6eae9ff482a0e64de1",
    "e0b8ae75e0abfb6a2cea10f026a20f64efafdf3092acae867f5181d068ac80ae",
    616,
    "f1e4d4918dc910564d51268b23ca17948d9767ed"
  ],
  [
    "0001662991",
    "fd22baa41973b38093d257d8e9b2f334aa3d1f04",
    "9a665b94c23759ba5cb2d50cf6144da0369f5e7e4494d9219b992334a328c5ce",
    "47d4b5eac5ccb4ddb2e12219f64fc3b43a478723a64ff6ff0371ea97f948ee86",
    617,
    "c612e7aea69d3e19f1c4b3342a6c9585335ed80c"
  ],
  [
    "0001672013",
    "b572e60493680baa7aa80d66e4a9c70863fad1be",
    "8e1b9118b4906c66e78bde29d0269f9cd3beaf0e249b2a3a80de578fcdcc28f3",
    "c02e95281c4aa47356b099aa745777b73973aca754fb0db2e73c607b0ad5dc3a",
    618,
    "c6a890bdc8d22a1789836f7cf49c7aa38e0bc14d"
  ],
  [
    "0001675149",
    "84a5c0bbd547566c4edc4470df6871f439d2a18e",
    "cc52d34bb21128904731d3984c9477dfc7635927d190c7d37ab1c3ebcb145650",
    "3fbbec532807aea06ff4c8439b62a6f6710e9b84be332ba34f9be9bde078ba5d",
    619,
    "bf91ab1cfba5f49e1262525eb2bcb5d36fd26cc4"
  ],
  [
    "0001677250",
    "30f4b07e227ed53e989289e385883c16bade1931",
    "84cac4e1ab21bed9be6c82585d0531546b3c0567d8c8a8cce19a7706ee4b089a",
    "870295f3bdaeb63e8aab7a2bf3e0b9184a39f7575dd32bc640604c34fd846883",
    620,
    "6167747a3c0ca2ab569fc92c1a53bd41e9388165"
  ],
  [
    "0001677576",
    "b20fa6eb69c6463c970530db1e0851807ba3796a",
    "319b5f8ad3b6605d2166313b5c2670c56b50b6fe79a25555383816a05ccb9c50",
    "335f5702ae613180755576a2b4e90b3edd726b273010792ff3f21e6964c6e8e4",
    621,
    "906d6e489623bf527d879e7e3fa725939db9c229"
  ],
  [
    "0001679788",
    "d5b853b251f6d0705f35848bf751913c1a5d2673",
    "4430aaaa91f1851480c92b072a035343f534df4920b305f70bc043a73aa22c6e",
    "76e619d3158663382f4ea7a182d6d756ad7b7f49d15151769dd4c2c937998ab9",
    622,
    "cc06940856beab796faf88931526c03beaf7cd27"
  ],
  [
    "0001685040",
    "1fe7412b7dc6b4653aeea19017f6eff36f4b17f0",
    "739434ba53b207715df8e9dc6a1981c0e9af11ac702b4901b13fd311fcd568c0",
    "0e0412741a31ead00e8d17906620524b8c1a0b28c3e486adc3ee26d7cdfe7526",
    623,
    "1085809bf8ea4ff4d3a88ddbd5f69252422d4ed3"
  ],
  [
    "0001689796",
    "f64873a4a6e6a145a3ee8c46d1583af675625b6e",
    "96f131e494dc51e0655aba34b11be2311c35bee6407983bbd2ba614efb046f41",
    "723c169d6b0a81302ae15177e74655b869b7431dc8a14e59c59ba8e61c8b0b84",
    624,
    "3b20609fb0c935a5b01187f51c84d114d0535be6"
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
  ok(files.length===48 && facts.length===48 && new Set(facts.map(x=>x[0])).size===48,"denominator");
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
      "0001562088",
      577,
      "19a28f6bd0be2574d0ed7be09a2fc1ae659621026910af3b7e3711e7845262db"
    ],
    [
      "0001580905",
      589,
      "1d4a22679e9f70f7f52da765834103db4d6aee1f6f5134a3eb3f2419b89ec8e8"
    ],
    [
      "0001585689",
      593,
      "35f0b79ca1e80fcbdcecfe1291e4e1c1e48d80d4339d20c9ad525a9f811366a5"
    ],
    [
      "0001590955",
      596,
      "970882d07a678e7c6c225c47c5c1a4aca62494dab23f70f655747c0a92fdc6a1"
    ]
  ],
  "annual2": [
    [
      "0001600033",
      600,
      "f29b1d20817dc39f4b62cb38f6906352f1ee6ff21fa62cb122845ca34c91a950"
    ],
    [
      "0001609711",
      603,
      "fb8ffb31451357e5444e8f90284cf9b7a76609ee475bbfd8c5d79964ea3d8a55"
    ],
    [
      "0001627475",
      610,
      "9e05380f7371bee80146aa61406d4296fc4ff739c0ce2495e86de590dcaf09cc"
    ],
    [
      "0001660280",
      616,
      "cbfdb6a415bf30a3998dba818f6841e03818408710c30a7c5247bed9ac393d6d"
    ]
  ],
  "quarterly1": [
    [
      "0001562088",
      577,
      "19a28f6bd0be2574d0ed7be09a2fc1ae659621026910af3b7e3711e7845262db"
    ],
    [
      "0001564902",
      578,
      "5c0b74b72b2a8832f238ecb7f5609898b2e5744760419bffe38ad32a3382a27f"
    ],
    [
      "0001569345",
      580,
      "b88124f055b161ee45dbac8f65dd5cf1b2c437afda3d10b7b910b99736b54493"
    ],
    [
      "0001575515",
      582,
      "a57c89e872e2079e856d5b7912e9ffaf6958f76ec0edfa84386f26a9401313e6"
    ]
  ],
  "quarterly2": [
    [
      "0001579091",
      585,
      "5e57d4a951fbdfd20acf97d0a538610517598a8e21c31268014a9dbb38dae3c5"
    ],
    [
      "0001580905",
      589,
      "1d4a22679e9f70f7f52da765834103db4d6aee1f6f5134a3eb3f2419b89ec8e8"
    ],
    [
      "0001582961",
      592,
      "6ffea8e25628d51714d4f06ea1f3b287fd381742c8053b284d8f94d8106bafa6"
    ],
    [
      "0001585689",
      593,
      "35f0b79ca1e80fcbdcecfe1291e4e1c1e48d80d4339d20c9ad525a9f811366a5"
    ]
  ],
  "quarterly3": [
    [
      "0001590955",
      596,
      "970882d07a678e7c6c225c47c5c1a4aca62494dab23f70f655747c0a92fdc6a1"
    ],
    [
      "0001600033",
      600,
      "f29b1d20817dc39f4b62cb38f6906352f1ee6ff21fa62cb122845ca34c91a950"
    ],
    [
      "0001609711",
      603,
      "fb8ffb31451357e5444e8f90284cf9b7a76609ee475bbfd8c5d79964ea3d8a55"
    ],
    [
      "0001617406",
      605,
      "71ca188bb27d3a9f3534f585c751619f0cc0ea2c5f9af18815d402120c81a700"
    ]
  ],
  "quarterly4": [
    [
      "0001627475",
      610,
      "9e05380f7371bee80146aa61406d4296fc4ff739c0ce2495e86de590dcaf09cc"
    ],
    [
      "0001637207",
      611,
      "ea8eaf4d4eabb9183879a26dbe49010dc49bb3fd5defac66e6298631a5080151"
    ],
    [
      "0001639691",
      613,
      "5c0bbff6987a6c0ace5ae95f41c4381ef321c44d7665d3ecc98db8d973d9f14e"
    ],
    [
      "0001660280",
      616,
      "cbfdb6a415bf30a3998dba818f6841e03818408710c30a7c5247bed9ac393d6d"
    ]
  ],
  "quarterly5": [
    [
      "0001672013",
      618,
      "17c1dc8f848ad50723c6e49f64314f4b413604e42e2140bb14e0a165445075f8"
    ]
  ],
  "ttm1": [
    [
      "0001562088",
      577,
      "19a28f6bd0be2574d0ed7be09a2fc1ae659621026910af3b7e3711e7845262db"
    ],
    [
      "0001564902",
      578,
      "5c0b74b72b2a8832f238ecb7f5609898b2e5744760419bffe38ad32a3382a27f"
    ],
    [
      "0001569345",
      580,
      "b88124f055b161ee45dbac8f65dd5cf1b2c437afda3d10b7b910b99736b54493"
    ],
    [
      "0001575515",
      582,
      "a57c89e872e2079e856d5b7912e9ffaf6958f76ec0edfa84386f26a9401313e6"
    ]
  ],
  "ttm2": [
    [
      "0001579091",
      585,
      "5e57d4a951fbdfd20acf97d0a538610517598a8e21c31268014a9dbb38dae3c5"
    ],
    [
      "0001579877",
      587,
      "d9642c348aa21bc9e668ede43047bef6b08450e5793a4f287133a37d380aa83f"
    ],
    [
      "0001580905",
      589,
      "1d4a22679e9f70f7f52da765834103db4d6aee1f6f5134a3eb3f2419b89ec8e8"
    ],
    [
      "0001581760",
      591,
      "e061fd46f8f19ebbd05cf65f6fd7fac691e037ebbb1edac5ef84a85186365fae"
    ]
  ],
  "ttm3": [
    [
      "0001582961",
      592,
      "6ffea8e25628d51714d4f06ea1f3b287fd381742c8053b284d8f94d8106bafa6"
    ],
    [
      "0001585689",
      593,
      "35f0b79ca1e80fcbdcecfe1291e4e1c1e48d80d4339d20c9ad525a9f811366a5"
    ],
    [
      "0001590955",
      596,
      "970882d07a678e7c6c225c47c5c1a4aca62494dab23f70f655747c0a92fdc6a1"
    ],
    [
      "0001600033",
      600,
      "f29b1d20817dc39f4b62cb38f6906352f1ee6ff21fa62cb122845ca34c91a950"
    ]
  ],
  "ttm4": [
    [
      "0001609711",
      603,
      "fb8ffb31451357e5444e8f90284cf9b7a76609ee475bbfd8c5d79964ea3d8a55"
    ],
    [
      "0001610250",
      604,
      "8aa08a53dd0de020547e265bb4ca28c0ce3111c89241e6d92e954efb48dca0b3"
    ],
    [
      "0001617406",
      605,
      "71ca188bb27d3a9f3534f585c751619f0cc0ea2c5f9af18815d402120c81a700"
    ],
    [
      "0001622536",
      607,
      "5cc79d38f2fc24cba95120cd1d6fc4de5e58d545ac4ca76a137baf845b3f235b"
    ]
  ],
  "ttm5": [
    [
      "0001625297",
      608,
      "fe05ace163ab0cc9317bba4fb028706bfc49d13daf7a81702c46c1c405654b58"
    ],
    [
      "0001626115",
      609,
      "b8749495bf59a7f775771ddd518bfaf917272bf025c9ca1afe9f952383122702"
    ],
    [
      "0001627475",
      610,
      "9e05380f7371bee80146aa61406d4296fc4ff739c0ce2495e86de590dcaf09cc"
    ],
    [
      "0001637207",
      611,
      "ea8eaf4d4eabb9183879a26dbe49010dc49bb3fd5defac66e6298631a5080151"
    ]
  ],
  "ttm6": [
    [
      "0001639300",
      612,
      "c8deca57f1e64b188120453141449373d20305b92dbbfb57ee618b4338dba6ad"
    ],
    [
      "0001639691",
      613,
      "5c0bbff6987a6c0ace5ae95f41c4381ef321c44d7665d3ecc98db8d973d9f14e"
    ],
    [
      "0001660280",
      616,
      "cbfdb6a415bf30a3998dba818f6841e03818408710c30a7c5247bed9ac393d6d"
    ],
    [
      "0001672013",
      618,
      "17c1dc8f848ad50723c6e49f64314f4b413604e42e2140bb14e0a165445075f8"
    ]
  ],
  "ttm7": [
    [
      "0001675149",
      619,
      "d49a082d8b2c57d05bb880ac965a070e7f4458915789a68eb2d9002aaff3f608"
    ]
  ]
};
const sizes={annual:17,quarterly:12,ttm:6};
const pins={
  "annual1": "d1935ddeb68c5a6f5b634d06b8299f084ab0330d233da1285994021d5da64388",
  "annual2": "829c56977106fd7b90f5f8821408d57631927e719f3fb7652e1106fc2353ed80",
  "quarterly1": "c9fed693b46c42d170c371e7c875b5f6dc8a32746d68b3b23b67fec2364f0cf8",
  "quarterly2": "846555cadbfc2e12d8442aa9585fb2504755c478dd8e5afe15678775179cc917",
  "quarterly3": "9548286948f5af7e249b162273e1c666877bee7b2323241d3391c1e0f9663b4c",
  "quarterly4": "a606df8b59ad331f5ebd39727f33465e8d939db19c9f3cbf95e164d106fec16e",
  "quarterly5": "cd59ea6fc8ad376599054292cd07ea24d4698968c0bb9235b6ded12ad4c8ed14",
  "ttm1": "fbc41e1815689781c6d2945b56022b422b2a36a139c9df02a8ef15269145ccf7",
  "ttm2": "81e6f09f4366472a7ad122f63a6f93684b675d6d5c728b6847ec1058a97da8cc",
  "ttm3": "7fd18ddf838173d83da9b0c30aee20f487126f134e37cde1897cf96a960ca56e",
  "ttm4": "48ad5789842079a8f064c3ae8e6789c0aae86014ff61ea7cd29234499c50e499",
  "ttm5": "63d691c2335516fabc3bdc1b00819721f6168f6259c600d63322e363010588af",
  "ttm6": "016f95ae902430848c93b7445b2b5c8617b6196a118f3a6094409d94526bd530",
  "ttm7": "1c58e889ea6ece48f97dd74799bebc98d1e341d5e3ded494d90135618feb7f56"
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
    "0001562088",
    577,
    "19a28f6bd0be2574d0ed7be09a2fc1ae659621026910af3b7e3711e7845262db"
  ],
  [
    "0001580905",
    589,
    "1d4a22679e9f70f7f52da765834103db4d6aee1f6f5134a3eb3f2419b89ec8e8"
  ],
  [
    "0001585689",
    593,
    "35f0b79ca1e80fcbdcecfe1291e4e1c1e48d80d4339d20c9ad525a9f811366a5"
  ],
  [
    "0001590955",
    596,
    "970882d07a678e7c6c225c47c5c1a4aca62494dab23f70f655747c0a92fdc6a1"
  ],
  [
    "0001600033",
    600,
    "f29b1d20817dc39f4b62cb38f6906352f1ee6ff21fa62cb122845ca34c91a950"
  ],
  [
    "0001609711",
    603,
    "fb8ffb31451357e5444e8f90284cf9b7a76609ee475bbfd8c5d79964ea3d8a55"
  ],
  [
    "0001627475",
    610,
    "9e05380f7371bee80146aa61406d4296fc4ff739c0ce2495e86de590dcaf09cc"
  ],
  [
    "0001660280",
    616,
    "cbfdb6a415bf30a3998dba818f6841e03818408710c30a7c5247bed9ac393d6d"
  ]
];
const fullPins=[
  "f0eafafb3ffb8d250b4808f1fe8791a38188579db69c4acf38803ad019c37f4f",
  "dcd1b43a2fff05fd2ddee8816cad6c7bad57a9a1a3b579957ddb5232db31898a"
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
  "c35845b5edcb72708936a82e2a5bf2e6633259a5951e497884c1d423e5e38e1f",
  "3655bde15d57fe8e8214bac4d403ca51e51a7bfbb40d86e94006537be5b25bfd",
  "0d8a84d1a674e04250d70c90a3bbd58a025f9944302a7d0c7ee325e310ffc274",
  "2b590abf90e1c1be019d4bb3cd393f1158b16941d8594e7de43b3d453965a528",
  "ca3554847f97fe0994b025c4adc9e7997c0e1c1cc21d02dd48716bd57a3c28bd",
  "aa3c0f2583ada9e147070ea4726538744b38ea38d9d452de3f3589f991904635",
  "af48b6485f0f46fa21c504c216672f9b680446d49b5b02a52dba27c79d07c815",
  "46e9097511915d3ae2bb9b251000daabf65f88ebe035f18ae258694876e9e052",
  "af448d8c0e47f135dc8141131e429fb3f8dba61377ac20122754f756851a8bb9",
  "84b34c6b39bb7d72397496d780d54ab06f008e3e560804104d479e9332f2ba50",
  "07bd6d100cded46a72be1e5c06890fc6e2d3092f19d0453a7f4e334eeb441417",
  "2f0d89167cda9f2f0a21c8fbd0ee02bb89814f5674b56b35061601dd52180c35",
  "5049d5627dfd259d9b46fa813bb51a1f7eb3b34f0051f4e239a8ed6ac0a85848",
  "ce6295f1415f8120463687023f86a47a33416b61ea551dd21fc244c9e93096b4",
  "6fed12ec62c02be13adbf6c382dade9b2eb1b8df860b95d98816bc1cf2d5df0c",
  "c05e3c308727d96512a42a0004c224091e352738dd2f027ec65d6f6acef3afad",
  "7f591dcf1f8783ebe97ff1f809a55fae189906e34a399e148a0164a4360a91c7",
  "f69482592db9b6c12680afa17479b1bc9850d0cea4b92e60b98c3c4271410db0",
  "946e4716c97a7b7e7c3ecdfa9d92ceee0d35fea9a1984b4ad1eb3b62fd67296d",
  "2f250265effbd0397728eb4730abe3829e2af8e8883ed92615908eb29c2ba3f7",
  "f0811c4950db13b90ec10e86b34d7a754de241801139870160174db95f060adf",
  "da42494a17551ab2e9dff66110e45204789a8d364bb36fbe122f372e343561c5",
  "32e4fa958a9ff27cb260960923546da214dfe78cb66dea9ce3be3418ec0f2769",
  "e805d76b8786fabb9e6e359ff49dd10107ae43011651eb751f2ebf9e5c8eadf0",
  "8ced7ab67e3a6257145983ec39bc3813a9c5347f5dd9400bce4762248d7c11b1",
  "4c10bd3ab002a3a1432a4071da08d94ef726b567baa74383a205907a8309c76b",
  "aca63e528d2be70d0492b07c84fc9e08ef15a91b394d6ad0ab0acf8e08cf42f6",
  "40c33b218c7892b877a256f2246d8895db0f08f2980d71f3841bbe686805e6b4",
  "d52a65060ab5fa239196ccb8f0933d791af47be03b00a039ea5c5ac0b5e9b66a",
  "9d8d0ffa29c1f5b0cd8963004ffada601484691dc82a95bd35b446372b5ab3a6",
  "d5cdf73fee53b383d0a7476f90e237b418e7f1570a7ee326916ee20bfd34a810",
  "5824b41414a504949a6308da2daf7b647dbb97d7b626ff40b57e1aa81b6d066c",
  "62f67c82b4eb7ac6776fc12e8b3644a93140a05e16767482e3b06e4b1e46266d",
  "a6ff45c54f1fc478604fdc688ffbf86c9877157ca2a2a76b2ca5bf54c4ff6c21",
  "94d9bbab640d33628a432b4b848b20a75e1d9b25826f871b82ff715962178e7d",
  "f0959eb99799db58d8720cf359141326f5da0ba6aba4501f4cc0e33df7e49beb",
  "46754dd39825928971e8a48eda4eb12839dc25b5544be498f86936831628fe80",
  "aa29d1eaf9f7d0fe7b0be808c7e35dfafd4fcc9d3b6dc06221261c776153dbb1",
  "c80197ec917287697e2af7ea9c9842696ed7edbd281941d54270875489cf144a",
  "30b4ca9cad3e0cfd359243adcf9103e7bfe3f53c5dd8fd957606c087976f7a5e",
  "132ab021f95373647e3f35660c0e50e786bccad0d93a00fbbc439e686b6ac277",
  "27300d274ca285f968b77a8e284c98389835f7d5e1d581cb4ccb27112598181a",
  "ac5efc1d11f4b92bf4808d23637f2c45f73beb0989bc60a8ae7bfe50d597a493",
  "2904814726dcc6f355fcb572df29c96bc1ed7ce52b6e6f54af2b56f41eb4e846",
  "c3ee23caf0d98d313a41505908068ee38860521c90db6aa1d6ff9117d66c509e",
  "86e41cf2d12cc4436e8482d9ca33f9846662de5f476d07878e866c81c35b1d19",
  "afa0092a93751ad8acd7f22bb73b5dc4394d6d3c4ccccb56cf9fe840685f5fd4",
  "87f53c79ed956e2864ad738c7fc11f21e35e3a5a70fb9fb2ff3a49d60a848897"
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

