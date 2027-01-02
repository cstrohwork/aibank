// US-only supplementary cache cohort. Frozen equals baseline for these paths.
// Rank by signed compressed size delta descending, then by CIK ascending.
import {calculate as prior,visible,bridge,availability,alignment,annualPath} from "./us_cash_scope136.mjs";
import {catalog} from "./us_cash_strip_scope121.mjs";
export {visible,bridge,availability,alignment,annualPath};
const revision="d4b39e8ab4d6a9d6e84d3d554488998c3e5ac70c",version="cs227.us.delta.146.1",vintage="2026-12-23";
const scope={"start":721,"end":784,"denominator":862,"baseline":"b5457adbec3a48f4549bc3f2c39a6ebd20a67135","current":"d3045f58fb8f51751f544a5e166103bcbab8e00c","frozen":"fc12aa5c610192395cdedbc364d8cda94f6427a1","projection":"901e669be19f11fae4cf697639ca95f5a80cb7d5","current_denominator":2734,"prior_denominator":1872,"byte_deltas":[-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3]};
const files=[
  "0001176948-1c4bd6c09376627612b89ee0e027a5df8e4ff48fe2eb856e0a9a01088f335380.json",
  "0001263043-66295d862fff2dd868f3f73ae9d619caba86edf985008f6a0258df15a91d3641.json",
  "0001267238-7b34d64d1f44569318affcb0455c3a0b17e747f5c455831aa38054888aa270b3.json",
  "0001273813-03a081190414b5a51e27ecf2c0edc33c1df603ab400bed3667a7d8300ddc4031.json",
  "0001276520-773c14bd3197f53f097a9224643d3782df6790280dc73759ec6a9c8b3c7fec89.json",
  "0001286139-0b2a697ad9292b6f01410722b0a3ee9297a3906883b035341ec3730051e3a915.json",
  "0001288469-4448eefe3150108a207ed13de6305fcb155a0b49e148761d2cf0e26aaf332619.json",
  "0001289490-d6af8cd2beeb89d89de92884c72e9f91351144e208de1e7289d654c9e285ad67.json",
  "0001295401-462a5ef7eac196a0f1bc7ebcffb3ff769f6415bc43a07e82e473f8bd1a5bca39.json",
  "0001297184-2b921b31e75af5e27c158c8216cd23a5a8e8772cbe80955a8fcb100dbebe2df7.json",
  "0001300514-b94852edde723a777e6d7366e821aedc6c9e9e05a224421e0daeb3c4100b8852.json",
  "0001307748-75f04488e8f407918c74c361d139cbad9c468316be4a0f37013c753cc41007bf.json",
  "0001318605-b8d358163c148b3028f875045492e9a826317f15deca5e029d51a570a72d8c7f.json",
  "0001326160-2140daa2caefa9cf073245d8c3407caf8fab3b8b1e03b11a38183749653667e7.json",
  "0001326380-3dfd2a35ad19ecc7b02528b620ab6b0f30a4c860e072a906e4f3fa821db11654.json",
  "0001328581-81b206710b5de3b0edf80ef0de53c52c56012516b2e7a5fb3b2b301e1a9288b4.json",
  "0001345016-f879f3d241f33ebfa1a0217591fd524e191294511e96828237b9c73c1012a52d.json",
  "0001368514-1ea605ad5d5db162904d9631534c00cd4f9009926c3d64403ff06a6448b66c20.json",
  "0001373670-9b8dde5b3bdd8599ee145e14e5517e7b9671ad71953b0e978cb167534232ca31.json",
  "0001378789-33f170d19888a6791342c56c5f9ec25cdcf6ff570a18e830be0e77c088dd3ec4.json",
  "0001404655-62f94c770284eda6dc65722657b2171cbeb7212cd36021370d33ae703efcff2c.json",
  "0001405495-7ec6dd3ec968eb9c5f72c695dd20212c49f2e905c91c233113834cd07d9ca6d9.json",
  "0001406666-75f6a9bf6c6a177089d1965236c99c3568b5b5a2e122cfba492adcdc5ac509a4.json",
  "0001413447-97bd0f18b6a8496334630c64cc3daa7db811a9425787b29fd6fe4afd9e8800dc.json",
  "0001424182-c58038a88691fe78541ff39a261015db79711c74ddef1ca63a6515e722bd4609.json",
  "0001466085-26f7232e3ef08fbb3b87512c757e8b355ef6d40620b49c5725b7e6c7fd53624f.json",
  "0001466593-ab53ec7b7f93c3856efe55ad48cf2b369b1ca0f7b5506198069d900dca406224.json",
  "0001467623-182c56d397db8c75ca1fe99685625dc8bc7b9a1e6004141d31caf16ac5b82ea1.json",
  "0001475841-b5ef75437456795c2829019eec9d3d1c46ac250588b493e438ba1b6305bad8f5.json",
  "0001478242-2956d20b31e7a755acd803b14b142575ebaeebfd364554a13dc1ee217c17a01f.json",
  "0001486159-0eccc06a2a5245f85a302a4dc66eaf63fc3e041b7ac7824d9d8cc1c08a94a2f6.json",
  "0001486957-52fa20d4d9cfdf049a9ab090e3a8c060966b4703a3d041a11d10371e650d0a32.json",
  "0001492691-85b49a642688be4218f0adbf81812bedd87356ba2f912cd25c82b5b9868ca8f5.json",
  "0001500217-959b2b066eff2fa230b591e097fdc0485367690b04112454d99bae73a9cb09be.json",
  "0001504776-b15f0d1c1a94a6933f7da42f79fae460a509878e58845260708a000c8519e4a4.json",
  "0001506293-d5f450eeb3ffbe2c8b53615ee936d2d7906edec71f419c3a0f55c6d5bb4ef9d5.json",
  "0001512673-1b8ef21ecf8cc07d240b84b3915279db11a666674f48735de2dc0add85d7ec88.json",
  "0001516513-b634adc5a90127080837def9dbed74e49ea1bfe78196aef1e757111011f4c0bc.json",
  "0001517302-b8986a67bc1d552dba11ada8018d9e2e72c1f07e70c626f50d0cb96270fd9f04.json",
  "0001519751-b65f57196e9d41dcebb8bfbb7bf21ffada9e8506d01069806dd41f8f38f877ee.json",
  "0001520697-11e87629819c59998e8ebb4f60eeb9237616052435a975a79d6ed24ef4cf99fc.json",
  "0001521332-286db6e25b8d18d6167226a81d685f4a8ca57e3721fb86f948d11debadc12421.json",
  "0001535527-6035dbedccbbf1b32385aa22ad35127708d796201d6104316fd859cff6294b8c.json",
  "0001539638-a05575e554c32abb01e871aec8135b363d2eb6d796a83eefec9946b23167b126.json",
  "0001547903-6c3f053822452e554c8ba53a2bb1461507b046ec3da129ec8adfa25d14bd22c0.json",
  "0001549802-1ff1095883ed64a06743f1118f4792c1a6efe487621f3fa72b46ba2b8102cf1f.json",
  "0001552033-90c6fce2a86c2e4283c6376b0c6250301afd0945ea92236211155078d43d87c0.json",
  "0001555280-eb322277fb3a4851abebde6b96b4cf140f207f5378a8f362a832350f744990bb.json",
  "0001561550-d7e72b15983df577248187e4977808ce94744358f61801a3ccb399052d1352c5.json",
  "0001567683-e80e775d2cc8f9d5ee42db09451bc7fe33626568e521d0ae56a2306426420ba1.json",
  "0001570827-db9008a1b9df69773b774267945cbe2d31387b4f4bd58dec570846c6981a942a.json",
  "0001571949-2816fc7561c4405acb557ebcfe8768cde95e95a72813d714e4f4ff20a87f485b.json",
  "0001578732-75142e569f28b5451728ae1d4c0a6b875297008b77820f122bff71afc0c0d3fa.json",
  "0001585364-678723fdfac4ada777698b47f1ff990b26b989007a046ec91aab138f0dafae24.json",
  "0001587523-e22bc6dc3dbfc53ea2bdced089fbaba20b640e4acdbb4df210bee7baaf8f19ed.json",
  "0001601712-13ac3bb00f0a7605f4cd45b2665d77d7153c53ec9a0e50fefe0bb05c578710db.json",
  "0001603923-c0d2a74eaa98da770033bf739ef2c2b841f3fe4cc0ccf21a5b8ce5f52c6af42f.json",
  "0001609550-d82b57398fc6254c7d5f3b4797331608c141b44c5856c110d38c609fda5a3a2a.json",
  "0001611547-22e525b8c9ad9c3e44b30082aabc55dbf3ad5fdd2086df3520f00c962697c828.json",
  "0001611647-3f657c10ff21f8975d95cd50043df6ea8ed0f56208a7b8ee1a5df3d6ace40c6b.json",
  "0001627223-26ddf5cc92b72c04a585550518ccd08a9bfc1c3624ff1cb2584ee66ef0ecca87.json",
  "0001632970-b9cdaf351e352f8c271e4a4881c6a2551131c6a4e619739b2552542e381fe9c1.json",
  "0001633917-cc6bb368141c27ad5a64dccd51cc4bd37201911dc8e4adb21f269dc27c48d54b.json",
  "0001639438-4b2a1ade4ae396901d3e93e9f2c83bf86618c19591cb21d60ef53013be7af54a.json"
];
const facts=[
  ["0001176948","13fe3cdd9e63d9c8254b3c3fafb8fda8a9dfef34","b8a60762767a1a73154757c6a090fbd7b896d953863aafce1b371abd36fc34b0","449eff13f45cb462844bcf24b0426701bef91076a1b40d2fc2134284779bf34b",721,"727e15fdf99953aa9140972788f2a5637d081b40"],
  ["0001263043","a023bea3aad22c31d305719350e864ac05946a0f","2843236a2e393b2c573082738d79c856e08aa598e2c67e7d68dd191a70ef582d","1ea364ed2d8b821136355e367b7f507285f6e9374deddabe2e6434a2aacc2b28",722,"0b481bd986f05903f6b7c867bfb3fbb0be77926f"],
  ["0001267238","abb9113dcc1b37f085fecea067d0d233f423e18a","a5516bfeea65db85a11baff4cb6119f3e689ce88ffbdc1fa72a06f170a9f5ce5","404c63a1d159e3134e065030a66e7c21cc7da686f0da12f26c13c26de4136449",723,"d527deb54b36441eba2078ad786b5f212a5a9456"],
  ["0001273813","7cd0eafb044058ab07410ed60879d60a9d480258","985eb2b35af1a122eff8009c3235cd73927f11628758041bf29730986dd6d29b","4dbc6e8be9499a0252d026bc94c03b0b0ef353a1964892ad180ba3bf3e17bb9d",724,"d39b8df7ff5079fc7cd380e77ab9ed078a55b4ae"],
  ["0001276520","a2b2eac159650639b603ceee2f104af4521ea65f","2ba82a5c151283faacc832d4e7bc25af5ef9ff13297ef73180008b09cee409f9","0e372587c98e5a3a1ba6d83582fd85baad516ee6bf280da61bc43d6b92593f51",725,"b9b6aa27ad122a55eda93277b273c5df1a2ea5f4"],
  ["0001286139","2d53a26d5f6a44b0346aa3b5876286f5ce5432fe","d7b0c7d5db5a610a3cf053d69759a956aa462f537ab51b35abb2be0a5db540bf","bcd5cede4bbd490ce05f7650e23ba0542e7f75ce73f2a3a71bfd1104877bab41",726,"362fcd9334814e3bb6a17667ce64c6d5225fa58f"],
  ["0001288469","e23dcc82a461232b102f7a3565ba8a483d6729d9","83a1f043cebe1abbb370ab1da5107be567d4804bd3df94798924c4015bc0ef0a","54956771bd5043746b86bc051f721afc414acd335cb27a8f0983b66e6e59072e",727,"7cc7389e5fb5c6ef60a4077e32b79057aea0ec2d"],
  ["0001289490","f47946051413f41745af450ad0b66dabcfa3c58d","f94100dac35fe4a74ad1c0085b4c6a4c3e1b60f3a54a9a41336845838ef67cd4","1ff90ef8e6f3f60447d5ed720b9a29e2b4c3967d42223beb0d61184b515feac9",728,"6c62cbb1ba69516745a6dac4e130f386d2e08334"],
  ["0001295401","45ea0cfd3408f1ab75027b8bd138a51ffae7f1eb","6a4aeea91162a062a23e26ba94ece172979e9a84086d52454deea9724b1950bd","e8303e6d70f7a5a1eb4577ae5d32671cbd3bc9142bc4c36be9e943eaaba8c827",729,"96cccb1da76ccf6284807fa979040522593be7bc"],
  ["0001297184","1618b398c1d28ff50dac39fc65381b9daa1ba538","069cb829cdcf434a5415d74db97fd2957c0ee7ba1829a5ada060791a763d454e","6cbdd60f67173bb5e97bbf2365f198530fab8b2f46938e2a1b0612501507d6a6",730,"36f746295e04f084560ee1899dfb65affd962ec3"],
  ["0001300514","bada939ea21fbb9785e0af82a51c1706f570e4f1","1d60c52e3fb940ffee9d869822d6b510014f0fd5b337812f79a1d2178751c1d9","f1d3558ca918c2ab1a2ab60c5b1c9b61025de7f4bbf5156f653f261518ac89d3",731,"215ffb5626a6a978a33edb09a2f9c181362f0d59"],
  ["0001307748","216fd6878e15cdd048e7595bdd4b54f3db6c41cb","728275588ea83e6c16ff9b257d3113bb112cdfc586e47aeaebf96137fd22f752","38ce01d5fae3c1ea1d71ee33dc6888df895956dc23654da8f9ffd495b7354d30",732,"0efb1d691a2512b092d0d23e2ec9ba14100d55ca"],
  ["0001318605","a22c38e165498c483ee2a60a756fc1c6ddd001b8","cab14457c6e4c637bdf601ede9f7d14ef41912b28f38a6853a7b2f5d4a80a4ac","92ccc7719eb58f98f9a96b27376ceee9929cde351094cb14d4a01c6bc9c3cf2f",733,"c3bcd221ddccd1439fb59305ecc0b048aff7f3fd"],
  ["0001326160","f45fa52fbd7f2dccb1b44a9e203ef71357e8b3c9","489de68a0bb8bde74b89970be9cee0187f3a7982372059cbd5f5a8832c4875be","11301cbb85f1b5c309fc6a78d37b73770d2363ef9cc2a613959be665bb951df9",734,"aa784264057c22836e7fe4346d904fa69c4a220e"],
  ["0001326380","89217cc2d23706081744c3493b5a60a2ec79933d","b2accbe609938c400c617ea18963e0494ff2bc43ff2747df762e84042a901673","60f39933c05e70c88834382d2477d7088043e218cf9fcd4c1bccb6a559f822aa",735,"8e515e3a1ae2b4c130a5483d9aa3594795b06755"],
  ["0001328581","48c98ac236da499e0757a4084d4f81f7ccee3190","06d7f61cda6dcd538fcf2ee3c2ab29c12bdac44e2425b16893442712a182a385","f926fc680410b4face5611d49fca220f9116837b2b1ae90fbc6a6bb5da9eabf4",736,"e7ec45f2be81f8aff8c837b78f413ed63cc99b4a"],
  ["0001345016","2140ceb5e3134a891679e97283801fd177a7ab00","d129254aae0ad0212b645d1abb742e473e84eb6ec65ccd018805633ca959543c","cd7dd33feada9e39be9da41637d2c72221ce90dbf46b38917462fc08de9ea4c7",737,"7c6e294ba51ba2921bcb9601d1acf71ed3d2807c"],
  ["0001368514","f6155c4b66191afd54bd964258c1247310a64713","927f92335cdb136c8505f1235e9276b68c49fdb5873ec58b04d9f6fa5c2e28e8","4f7f55d8b827e026b60bd6929b657bab5823a48e42ee8edb6556f54ac4d8822b",738,"6675ac5cbeb744075d6c927f377bb33ad48bac47"],
  ["0001373670","a04821c00c7f802655ab6f53296e1029b887ad41","926a199382701c1376f41b7b61463339b730e2ac56cfda4d02ab4fb5dffe85c1","32b3a33f0743a82402cc66f59c70b36ce3f420c9189f809f706c9308a719d241",739,"5d7aab2ad9462f14f4b0c19c373a80a8e6b0489b"],
  ["0001378789","9265d0c2cbf3b6b4c34c16e397777ff368f9cef1","fc0ef9911513c058fb0fd1d16641e5f06bd513ca82ccd60a43110fb26646ab7d","deda202a829265b41c299f98a5ecee71a5810a78040a26f121932768afb3ec96",740,"acbb6cb755e5fd9a77eae894326c44913324b360"],
  ["0001404655","c015bebbc7e43e65ad3cfed3b57ee49d11092277","aff0650b3cd9e466f0cc60949dcdfe12abf6de60d5376eef3451020e2a23f204","3978b55ec5a9fa04c1db3dae8b9e0eed9280bbf97de181cafb630f3fd375451f",741,"a49d0f48d7175a399762e8d70d4d46bf39657f16"],
  ["0001405495","422adb4f8bf87d66e885166388d34ae9cd23aea9","c3df9a77cbcbc71e55710587ee30014f1209f7b57831d81f3f7e06da08f0407f","c9087468cc05569136eb5fcd610e878197ce9a048b13c42bdd462bbe8a0a7ca4",742,"650759f28c92703c3e59502e19a4233de3ba2674"],
  ["0001406666","80f9dce5cf1ec7cdbd06c451457659b992b549f6","a2022ae42d1ab5ff5c6d49d9281b8b598b967b2a9780cce9eb8a14385af93b85","5752d3122f31cf84e142a344679ebaad9408b2deb23eb330ebd93aae24fee008",743,"5fc4e698ca553782f10188b2739d68bf928a1162"],
  ["0001413447","89cb9d7fd962450dc2b4a0b89fa72c17008066bd","b175f64d4ab3dbd93409d18c845773dfb3a5af6df8da234c31a384d1cc684191","13cd74c8bac303a194acd2839b1a7614f081d52aa8e1cee6343fb28dd9b63525",744,"8151545ca34273c1d672b6e8e4aaea83c6c1e0fc"],
  ["0001424182","bb565a488d16490c2015a4b1b748fdb0f5a0a9d1","5e832d448c885abef69c082bcb732319dbca98841b1cb9da65012e4669fd0b8f","73e0c2e42248356079f0a1fc44340440f6a7c319782ec008385aff9713709581",745,"20a6e3b57d15d832f69a9a98d1df5f471e811197"],
  ["0001466085","8816d5ca3a74a9d9837dca1d95ae24130b9d831e","cc8372a4ae4e23f4704ec9915b95ac37e5398033a78f966730af85f081c91450","7389c360a3fd8ddffafb962be52f8a60aaa258f125f6a37967dcd1e23d3cb6ce",746,"c223971d0f3e5be09755b0dcd20e7d0d81af974b"],
  ["0001466593","fa65633a0ccc1519c2df850dc418d98550f14a23","48a31dce60387bc15b679a3606e368729b81e00a9fb43e42840693e5a1c8d1d7","befcca508bc0b5f3027daab66d2f037a3e2b3a4d0684a791f3f29eabf754bff5",747,"89fcfde504229749f0d70ad37f8e0182cce04ac2"],
  ["0001467623","59f8736b23b7435657ba0a55409e80d4b89d3de8","c5dfa2a444b82767f748b9a0144c0e54851b7a1107d79823ca8d4f9c52c1e35e","9aba53246734a28c4a0933b545ec95baf20d15b2741551c158854d65e80972d8",748,"7a2ff446e93a690fc5c526007fa894078e850f2e"],
  ["0001475841","81cf57f78c419354fe448a187dcf1d691df007f8","ae3ea1efa593316e054bf4276af1a7a6f88573f76ba442b3390a09ecbdc000a0","2694b4c24f061fa2fb266df05c912ca5ce0f26c6fcb94c0cf7bf77c0799d2fd8",749,"c4f58475dc0b6a4914bc5ae24abaae4a511fa81b"],
  ["0001478242","d334372f3bfd5b8fd9f9837670e034c19109ec37","1b44d16cddfbfa269f5b80ee3b7cf3fdb830aa6f7dc5bda2490d0b8d01b0ceb5","605e9ffd37dff268d5c817317e7fe8b26a0181a7f59dc00464efc78cd57563cc",750,"a9403aedd0383c3918ee49086d178e21da899598"],
  ["0001486159","e1e65512ab75f1898935f6625535b95f77f9852f","6a7183ab0f787c439647b3c57cd0d375693d101b6e87e2a2f8a61dcf42e0a6dc","a63ac30c40d1a0db0661afb980042bb1932c37847702d9e31b726c8f3bd43cc2",751,"a856e4fc491c0bef077ceadfc2897b08c6db2a25"],
  ["0001486957","aaf1fb4f9bbc7677215bb7ce00dca592b250bf81","f44ef07ce2ab4fae9ffe503eed169647fc7f72887e556066d85f9b04fc536c22","a9fa55be0378f15d3e7b5b36564c87f0ef3f6e3ac64f91074d788da1be885fc1",752,"d8ec8c1e538f5c0d3be32200ea02a6e6fccdbce1"],
  ["0001492691","19311e579b3200b42eb8e6ebebe7ae0ba4efca0f","77aafbcd1dfd81e4c3be0b238073e0ad1265ff1ad8ffd4a51da6d0ee6949a5a2","eb35ee99f3fa290f7f82c855aefa49f3c359938d79f8e19120be20df9ea89843",753,"9c5094df69fc3559e8db863e6f42f57b24ce55f3"],
  ["0001500217","9775ef72ecc023d9a5ae8283fe167b35568560f7","7110c81d486a46f3888bfc5ab56e8671f79980f4d22e1b72a5cc08fc038f50c2","d667caf7a30c7f07686093a9fa33bd005f7f40c6c7171467d96d81fa0ce02079",754,"49873935d6ac8feb650d1cee90bbee3f5cb5b5f9"],
  ["0001504776","e506e5965b2ff4248a3c0c8ebb51e14f933d30b0","f12acb84223f9addd3dac6083c5eb6626041f63c3785f14066cd59cab05a4448","82c0e6df83a42cc1829fc5b5195b2ebad97e501173962d36dbde8d531b51a540",755,"386c6b91b7a7466ffc4ab87c888ae6aba6d6b5b0"],
  ["0001506293","4fd718526f844d7ce16fb2a1a86fff5814d3a558","4fd1c97e3739768fb31eecf497eae7b667c121e3236c72741815bdc29417195d","f500be8aac086956a12fa96342326af1c63783ce2f45ea48efa7b0cbe8fe620c",756,"b67d7d0ee1e0867c79a55bb3c15e6688d8bb28f0"],
  ["0001512673","e2c421ed0da3bff136a83298c5e651f7a368478e","0933d40ca7712a50182fc3e8d1439949a0a4547d718be1c73c6c06fe370725c7","88816382b53a5d7d8ffd2149ea97a01de253ee8db00ed06b3dc591e30a421f5a",757,"02cafe68c967d27573ac3016a3ebcf2862f7700e"],
  ["0001516513","88521b47a43d8c2009a187c1ecc8fe8a1816b0f4","c1b9dbbc53724e1ea7598690b258ee7a2841d84735705b5e1c8e8afa2e6146b6","753d8aacf8d72c4ec7ce363dc2879da3c4c39012d026e4b12192f743a1dcc378",758,"bd329e5a488b83e650cb2d5f804edf638eecaf56"],
  ["0001517302","1bcb764646568e8debf11e477b07b78be8a57796","bcccfa3628872ad7dd449f4b990c58ef8530b8d0c5580d401720eed1d063f7b6","adae7e86d7222d2962f80f06adf6a1264a18f00f233e7838b92a7156f2ef0454",759,"8f80e2bda0249259c91b7622a6f14bed3d25d6e6"],
  ["0001519751","6fc7a0fa63586a6f1fc06b37bd262a791c5b56b6","3de7d4333575f667312664518e922f64d1ee5fb0c6e1b9f13421b6989d8fbe32","c0fa251f7994d95ec01b0a22ac5fc34b9a5a05d98af1b8a9aaf47e88e76c308b",760,"ca752695f9e6bd33f212842695d66ba91c618712"],
  ["0001520697","0d0a230940dc2d8a42c3d804deb74a91d459f1c8","0efe54113b60d47381e9099e21b7a5cce52bc3674914469ad2f9cd63102bc871","15a2c225c832b3f06bebab713679a7dc94c2f394a03103e1bc03f29dc0185a3e",761,"6d9fe28fc90656eb088981fa296a46047dd5a4c6"],
  ["0001521332","350be6e68f046bdd785743d072eaa051f30d3c4a","1aad69de1d1aaa2fcdf64f9adc5d7315a190990bae86b2cba7fca578bdc3ad04","aaa23ef651c4cf0a2e5d87f9ba2999d4d457475773691080ededc58eb6caf82f",762,"d62a24c43fb919a9c5017c1d50739ef7a16c0fc0"],
  ["0001535527","81f654bdf981cde2276fd49c6c66318987548aa9","2867340b3afc966522ac1913d846eaded28abf315b6f7e20f6c5801530e762f3","855eed6262b839c2d352507524065d2849cda0d5980e50aaa1f53e3d1e6e9188",763,"5d8cc66b611eb4013cd90a63e9f41f417ffa795c"],
  ["0001539638","1797c1e4a24e714656f8055c839d24a481571f18","aa530140ed1cce1d3964fcc01d8d4eeae5434360783a0a60ebc8541d8cffccdd","19cf313e6d90594a53a072698d95bf3c8201c77ca2bdebd1f981704f49751619",764,"a3a6e9c36eb822be5d7dd955f76294118575ff71"],
  ["0001547903","86d5118db5f4380f5365d075966dcbcc9ac988d9","8d684f0c738607cc9312a4f77a14656ee17562545fd6fb87ac811c7821ac5ab9","82d50ab5a22c23de5e420eae72258b761cb7a7162c56f91ea7641fea59d02aa8",765,"d66f47a884edd487f799b4a66ee4e66837861482"],
  ["0001549802","4e8fb7fa93e768ba5852bc48924291347e8aa8a3","7e958e58ea67f4d26bac626e9e7475c4fd0d1c8c1445a2b58a531950f3ca3937","eb5ec33dc5bd62248af49df77285d5a349a86f68993adf725e201bfa8a338b8f",766,"7952372e27bfc12f5e9ce8a98331a7a9d80cd629"],
  ["0001552033","ec12c9a0b3ed17c864b8923f243f6fba911b5cb6","7fff1cdc6a9c6407070afd434522146488876b38570011c365a599b98d10330d","aa8bb60fb96447f78116b10075f78d4ffaea70038d462ae8df6bd2512524a784",767,"4726c18e50615cb5a8d91a50904a6a66fd71a37f"],
  ["0001555280","ca3ae13227499a9d156a47d4299874d069707d65","6c3abf1f273b3aa59be5bcdfbbf45e4d80e7dc2bd07ad996eaeddf9191eb1025","addfc45fa69377959a4e13dce68a8230aa23f1b1b6ecdbc834c8287b0b374da0",768,"aa8dfe28de13016a477d3ecbdb32bad979efada8"],
  ["0001561550","ab05a13071c6bfed25116435945f6fef6237f5a0","5c6dc26a14a21dfd4dd8afdaa0227e08f573f6f02e094affcf36feb85e4bb7f6","89b80b8a0a3251d645d47b6103ef013d76220e3f09ec4425efb839a63897adb0",769,"a5cf86f2ce4df6b689858f60c334a3108c690631"],
  ["0001567683","b176c7bb1d58c1493ad3c463273c6ff79a9a9831","f6d99c9aaa6349ccb006206e6af4e034b81a66d0fe64bd0bb18cc288525035ae","c726c366a6520deae7031cd7178458378199950b9c4bfc3b92185a84f6df20e4",770,"1e7c8da61e17b1f751711f7f1b04858fe1f3ede4"],
  ["0001570827","133d7e9c3a92dbd6c08d3710ce350d05202717df","03a372f3d82fe3ad8272c6c4e086d7872fc7d12c152d3d7cd8eb7bc88ae8638b","331a48cd4dcd014266bbe95e7fd3ca651482aef5da5a58e75bc0f27936cc16ce",771,"c394774a4e4c98563e12792f9c26599649a2f931"],
  ["0001571949","b4eac684a6eaf1d7ccce5f04d093befcf1b7ce9a","d700c935c59d1370f9d976c0b162f732d3c330c5afab61cb215a4e6ae9a9c5d9","d9720e66185b3e70a0acf7d9c4581ae8f606fe2c823555e70fbef34abc279aa0",772,"ba6fe5013db7b3387eaad88821b9a1ff30a510d2"],
  ["0001578732","6ce22e4128e1be676f77bdc8fb0dea7a76a6a382","2edd4161734feb841f7cf06c85048feecec9241858d9fbdda16102c9ba0083a9","ff8a3ffc75c9428b6e6ed530cdcd9e7cb390c56bbe9b99761703f7f2bc232101",773,"c12759137347924f6148ce5b1f8ccfdd546ee602"],
  ["0001585364","7bd20a9bbba8f14771acff727aac1ea4fc6cac52","dc5308e5ad8b1f41edada9f213cd1476a00ba74125a83e2d18f9f14392c24dc9","ecdbcfa6e5b2b5b4f14e99a58ea63ce2aa3b6196e420b1811c3576dae739734f",774,"d0d02e2edbb286de22346853b7449c26e69c95ad"],
  ["0001587523","c9170b5b40b4968e50d1e2f07622db8151eac0d6","44e0535dae92b72487884a8075dadf9fdefb05a6fd999aed7538703fb8f77035","fe13ee4843061fdeb17f4ab4f2f97e6c6ee9c89c0518c8681e73fb8cdd07c99b",775,"a4fd257df01a862f716a7506ce0a00519f661e62"],
  ["0001601712","fcfd9f385a16d0a547987e1835c869647c0a32f1","43f08630fce54c57e1447146085175361573f378495d420a41db234f0dad73ad","d7094bbbea1885e53ee1c7996e9a7282506567e7018b72b954bfec1b18843e05",776,"8b23101b4ea4fe43025ce400d944aaf04c9a532a"],
  ["0001603923","92de85ccf39956f31caca68f17faa4065c05dee0","d2b69889527b8105fde809d7f4169861cb3dd983168607049ee716131ca31964","96d405c8d395e7c7dd5d34c3b973aef5c14452216e412000f07c6cfcd1b5bbae",777,"4b6e962f2414be8ffb7f769d79681205bdf57b06"],
  ["0001609550","275f6898e6ff92c1d2606580584140e5296ff886","747d46073840fd1bddc7a34ad2dd0f8c87e52a2334a2e3275cb45a889786a8eb","cba106a69e308604e4af64bf1b2d8219d437700475cb2e13fe673e2506b2bcf6",778,"69252ccf083cd18cb4d45f0dbeb38ce9680ce4ea"],
  ["0001611547","8f1076d1682104cd1dda323ebc654de393faaf93","685335b7371fefd652c7f2510c2da4ff9efd8253b5de2ad5545b092697a479f7","29485ddf8ad391b4cc71aa88362fb79ec5a430ae987fdd1b86252548c591b42b",779,"e3d3a4d852743f0624761a698fdcc97242e94d79"],
  ["0001611647","636eeebb6068b4adea86913f3c0c1a7e537c88e6","cf4dd4b199185717c0ebc5bba5cb5b44bea3ecc9b3637581a2d31d21d0e29b59","6abbd66525bf40e5385fbfa564b29969928395b5db43ffa65a4b69f90062063c",780,"8ba159b987fd778867448f468685bef4a767aaf2"],
  ["0001627223","1c3ad3b75fdcb2a3e33fa477ca621c270a98964e","3bb805cca79ae373722e52ad8bcb5eab90adea44213bdb5de140c6ce4f05aabf","b5a3f06e0cebb35e8ff33d059aff8f6a13a14210f13f423002f939651dab3b0f",781,"9f11b2a524b7049b58d647bbb50f4e496c9459a2"],
  ["0001632970","4f2f2d72efd9bd0ecf6bda219642d73802fe2b6c","ea87244e2facac3e29d17b07cae4930a0b3d5d9f462fcda3c6e8cbc8bf6a1b2e","c3b5a898c41e3bd3f1265e8778f4ebcaffd7a4c81f1f01fbb189a467e9a93c48",782,"7898e8039697636805f1755a0502ffeae69cc5f2"],
  ["0001633917","e9f0269300b35429a6c0e2517b2362d91765f3e9","30f70e935c54277237e3f1e2d04fb3999662a76ed7a529b12889be7b5f5b5a5b","0369e1c53ae6c23a424b62e04d36d1afa98a27a26a3b0154df120e1b78a3829e",783,"b6c0f11349c1d1907ba4f7602ed49c708fd76552"],
  ["0001639438","e5bc1ac4695812dc9c3e9b39897ccea48b2c5beb","4fcd355531ecb11ceda739dcc0b4fd47f4b66462ff87e705ccf7784ec5353a22","24d184fd8520c65ec92c9063e4261850e1a2198ea3621bbd55e82004e1b821a2",784,"1c9fa0250a75922fc38f8fda4ef56d4e274c44f0"]
];
const digestHolds=[];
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
    // A matching normalized extract cannot prove equality of upstream filings.
    if(digestHolds.includes(cik)){
      quarantined.push({cik,reason:"upstream_digest_review",upstream:cache.source_sha256,admitted:0,exportable:false});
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
      "0001286139",
      726,
      "8b40f7f154c2fea5484bbc4a312cb555b389bcfe12e17e46fc2c63b694e8699a"
    ],
    [
      "0001318605",
      733,
      "7575c1f8b65ece5f2a072fd32c3521453d3ee6b4390c6f35230c9a00eaeccf86"
    ],
    [
      "0001328581",
      736,
      "951ca862552fe8f1f6557ba233704f7d3c904beac694535f9091d2fde70fc2c7"
    ],
    [
      "0001345016",
      737,
      "219fffd90dd43991c53d99aa2852e052ae6f882e520f994b96fb40a334f269e4"
    ]
  ],
  "annual2": [
    [
      "0001404655",
      741,
      "7edc2f2e74e4b6dd2e022a36dd68532c43ec512a114b4452844c474ba884f5fe"
    ],
    [
      "0001405495",
      742,
      "2c947980cc320c0c6f0eb9cab27cefa8e0d7ae1696f1cd947f785e32722ff2a6"
    ],
    [
      "0001406666",
      743,
      "f9c241cda3c3da51c450ea72e3839e0939f8d3446103865bf9b2a34cf813b92a"
    ],
    [
      "0001413447",
      744,
      "db2e42ef4dd7583957a673e39c29dbbe6af3c75420fda0be00b9234324f4de18"
    ]
  ],
  "annual3": [
    [
      "0001467623",
      748,
      "59ed0fae161b2275ef1637eb08e64d5faff36aabb3a53347e9ca7db7ccca7de7"
    ],
    [
      "0001517302",
      759,
      "a5f8e4779009fa9c0e8e5d6cf691d2d2b2ce76161e68a58cfad029b99ba9afce"
    ],
    [
      "0001561550",
      769,
      "335fbad020023ae60def336b67283eb6bddbc2f34907cc5d7ebb147dea55e2fd"
    ],
    [
      "0001570827",
      771,
      "566f275e0d5de7b3a84b9cf42525c3bb294773990809f2f8bd83415abd1c153e"
    ]
  ],
  "annual4": [
    [
      "0001571949",
      772,
      "223cbf088960c147fd68c39538a739719f0a1cc5961c0f0f0a51dfe39aade7dc"
    ],
    [
      "0001585364",
      774,
      "daeee2e8e6683e1098be6cf3e2c20bd73017134e248089a63f84872149016075"
    ]
  ],
  "quarterly1": [
    [
      "0001286139",
      726,
      "8b40f7f154c2fea5484bbc4a312cb555b389bcfe12e17e46fc2c63b694e8699a"
    ],
    [
      "0001326380",
      735,
      "61d08e8a24dcda749f0d7b0ccb3c95b741d96c8a42e519ec65e64384661b4e86"
    ],
    [
      "0001328581",
      736,
      "951ca862552fe8f1f6557ba233704f7d3c904beac694535f9091d2fde70fc2c7"
    ],
    [
      "0001345016",
      737,
      "219fffd90dd43991c53d99aa2852e052ae6f882e520f994b96fb40a334f269e4"
    ]
  ],
  "quarterly2": [
    [
      "0001404655",
      741,
      "7edc2f2e74e4b6dd2e022a36dd68532c43ec512a114b4452844c474ba884f5fe"
    ],
    [
      "0001406666",
      743,
      "f9c241cda3c3da51c450ea72e3839e0939f8d3446103865bf9b2a34cf813b92a"
    ],
    [
      "0001413447",
      744,
      "db2e42ef4dd7583957a673e39c29dbbe6af3c75420fda0be00b9234324f4de18"
    ],
    [
      "0001467623",
      748,
      "59ed0fae161b2275ef1637eb08e64d5faff36aabb3a53347e9ca7db7ccca7de7"
    ]
  ],
  "quarterly3": [
    [
      "0001506293",
      756,
      "390bf2c96f7fe547d170923d692fe831b53741a3031c7c1d5ba8895211cffd64"
    ],
    [
      "0001552033",
      767,
      "03c3c24bba303433a132975e083008f769f1bf1eefd5f5343aba925cabef4c16"
    ],
    [
      "0001561550",
      769,
      "335fbad020023ae60def336b67283eb6bddbc2f34907cc5d7ebb147dea55e2fd"
    ],
    [
      "0001570827",
      771,
      "566f275e0d5de7b3a84b9cf42525c3bb294773990809f2f8bd83415abd1c153e"
    ]
  ],
  "quarterly4": [
    [
      "0001571949",
      772,
      "223cbf088960c147fd68c39538a739719f0a1cc5961c0f0f0a51dfe39aade7dc"
    ],
    [
      "0001578732",
      773,
      "438e5fd0c8e5fd154a774680c4b8965c95b8bef74aa1402dfdce7b35f0c0c405"
    ],
    [
      "0001585364",
      774,
      "daeee2e8e6683e1098be6cf3e2c20bd73017134e248089a63f84872149016075"
    ],
    [
      "0001609550",
      778,
      "c014051dddb050af8323b0a704efdc21787bd8f546f78e050dc1e908443a71c1"
    ]
  ],
  "quarterly5": [
    [
      "0001627223",
      781,
      "2d7b88f622072dde34a5c9a37127f0331a98191517b40f569709c991d565fb9f"
    ]
  ],
  "ttm1": [
    [
      "0001267238",
      723,
      "96b38e4c230f290b5bef20fdda61af9590623c9406ebe010c06b97fab9c84d0e"
    ],
    [
      "0001286139",
      726,
      "8b40f7f154c2fea5484bbc4a312cb555b389bcfe12e17e46fc2c63b694e8699a"
    ],
    [
      "0001297184",
      730,
      "b3b58ddb6402da9462c810d9d2f747526a77246d45d976b83ed1483f5b71a944"
    ],
    [
      "0001318605",
      733,
      "7575c1f8b65ece5f2a072fd32c3521453d3ee6b4390c6f35230c9a00eaeccf86"
    ]
  ],
  "ttm2": [
    [
      "0001326380",
      735,
      "61d08e8a24dcda749f0d7b0ccb3c95b741d96c8a42e519ec65e64384661b4e86"
    ],
    [
      "0001345016",
      737,
      "219fffd90dd43991c53d99aa2852e052ae6f882e520f994b96fb40a334f269e4"
    ],
    [
      "0001368514",
      738,
      "e380540ac214a14c6e71c1216a9f30411edd595e939ff97869b69bb3da327654"
    ],
    [
      "0001404655",
      741,
      "7edc2f2e74e4b6dd2e022a36dd68532c43ec512a114b4452844c474ba884f5fe"
    ]
  ],
  "ttm3": [
    [
      "0001406666",
      743,
      "f9c241cda3c3da51c450ea72e3839e0939f8d3446103865bf9b2a34cf813b92a"
    ],
    [
      "0001413447",
      744,
      "db2e42ef4dd7583957a673e39c29dbbe6af3c75420fda0be00b9234324f4de18"
    ],
    [
      "0001467623",
      748,
      "59ed0fae161b2275ef1637eb08e64d5faff36aabb3a53347e9ca7db7ccca7de7"
    ],
    [
      "0001504776",
      755,
      "c470e8581d8cdd3a74976c7d961f6562706a0f770ff0c90a46d8473fa72abfcf"
    ]
  ],
  "ttm4": [
    [
      "0001506293",
      756,
      "390bf2c96f7fe547d170923d692fe831b53741a3031c7c1d5ba8895211cffd64"
    ],
    [
      "0001512673",
      757,
      "6554146b53e263b212248093b10add08bd947ef95b1cd6b3020cd5338d297b18"
    ],
    [
      "0001517302",
      759,
      "a5f8e4779009fa9c0e8e5d6cf691d2d2b2ce76161e68a58cfad029b99ba9afce"
    ],
    [
      "0001519751",
      760,
      "d82e71bec7b11d9f02f9a37b368593c174fd32a858f856cfb26c83c3a32f26db"
    ]
  ],
  "ttm5": [
    [
      "0001535527",
      763,
      "940774bd324d8f964e3e9eef37a2309dd70cd7efae278aa225fc0ffdbaae215a"
    ],
    [
      "0001547903",
      765,
      "d0926ab47d3263b7cca732f3eac3eb492d110015655a9ff2f2191f043656aae8"
    ],
    [
      "0001552033",
      767,
      "03c3c24bba303433a132975e083008f769f1bf1eefd5f5343aba925cabef4c16"
    ],
    [
      "0001561550",
      769,
      "335fbad020023ae60def336b67283eb6bddbc2f34907cc5d7ebb147dea55e2fd"
    ]
  ],
  "ttm6": [
    [
      "0001570827",
      771,
      "566f275e0d5de7b3a84b9cf42525c3bb294773990809f2f8bd83415abd1c153e"
    ],
    [
      "0001571949",
      772,
      "223cbf088960c147fd68c39538a739719f0a1cc5961c0f0f0a51dfe39aade7dc"
    ],
    [
      "0001578732",
      773,
      "438e5fd0c8e5fd154a774680c4b8965c95b8bef74aa1402dfdce7b35f0c0c405"
    ],
    [
      "0001585364",
      774,
      "daeee2e8e6683e1098be6cf3e2c20bd73017134e248089a63f84872149016075"
    ]
  ],
  "ttm7": [
    [
      "0001603923",
      777,
      "01d067e0b55d3f8aab0967ff4810e2fc2e4b361939b6248e46b85fe3baa518d8"
    ],
    [
      "0001609550",
      778,
      "c014051dddb050af8323b0a704efdc21787bd8f546f78e050dc1e908443a71c1"
    ],
    [
      "0001633917",
      783,
      "56c2a44b1145cdc5b14211602b41af86ffc5841657dbc6259f37480b6d93ee49"
    ]
  ]
};
const sizes={annual:17,quarterly:12,ttm:6};
const pins={
  "annual1": "c42be0c5395b5a96655a75a0e401e04ac92997e75bfde634e861a62cc073db83",
  "annual2": "e843e197aed8403f4830c293b9054f553f404065f2a3ad2eba4b0bf7ebe9b45f",
  "annual3": "bcdecb680e75d024cb20cc3476f3c489f5893c9e0de78403c30a8019a11dfe57",
  "annual4": "e2d1c86767c285e32a62b9adf562d3cb06af48149bcb722a9f27527f59650a38",
  "quarterly1": "a10292526fda9d54c2f594a768fea0f8858b023c908c249bc785466dce624d7c",
  "quarterly2": "fac8ec082e6806d48e05897b13f5cde5f045a82bef1dd1f72c35963eb38f31ba",
  "quarterly3": "18443ab478623b4f9c56678b8f25e54fd7a19373481f366b9c66676b0a4b34d9",
  "quarterly4": "daf93684aff83b7e758e18e5d998bc3d5fd897ecb3976043b77e3403cca74266",
  "quarterly5": "f16036810607dfa9af5d76e98fd9df9ee223e067ee1cb81cf08f81d6880ab6d9",
  "ttm1": "6b9cfc85db4ba8dbbdb8e2bc8bd0d29cfd58944d65fdcf7672deb1edd23d6940",
  "ttm2": "a6dd9a51555dd54dbe5dae845ce0c9e02d2b74a535a6edf9da40a39f955f4091",
  "ttm3": "816a64ae297e563e44712169fd59ceaf24f78568fae46379d56ce5fb52e3f5e5",
  "ttm4": "ccc9c7c321b48541e266654254c59c7371aef22c535af2479ed28b07b20e6d9f",
  "ttm5": "2e84b1c99028e065c71dada22f1820d34577a7fb1e6f110b33250f9ec148a7e5",
  "ttm6": "f8a8867cd2002b09b3626f2f7ae3f1bd4dc1e6ba2d6b10bb9b8ad35919ff22a9",
  "ttm7": "b6227c222ad8987e61f084fe87dbd19a428a4db6d7dc45f10b37befc497d3e00"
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
    "0001286139",
    726,
    "8b40f7f154c2fea5484bbc4a312cb555b389bcfe12e17e46fc2c63b694e8699a"
  ],
  [
    "0001345016",
    737,
    "219fffd90dd43991c53d99aa2852e052ae6f882e520f994b96fb40a334f269e4"
  ],
  [
    "0001404655",
    741,
    "7edc2f2e74e4b6dd2e022a36dd68532c43ec512a114b4452844c474ba884f5fe"
  ],
  [
    "0001406666",
    743,
    "f9c241cda3c3da51c450ea72e3839e0939f8d3446103865bf9b2a34cf813b92a"
  ],
  [
    "0001413447",
    744,
    "db2e42ef4dd7583957a673e39c29dbbe6af3c75420fda0be00b9234324f4de18"
  ],
  [
    "0001467623",
    748,
    "59ed0fae161b2275ef1637eb08e64d5faff36aabb3a53347e9ca7db7ccca7de7"
  ],
  [
    "0001561550",
    769,
    "335fbad020023ae60def336b67283eb6bddbc2f34907cc5d7ebb147dea55e2fd"
  ],
  [
    "0001570827",
    771,
    "566f275e0d5de7b3a84b9cf42525c3bb294773990809f2f8bd83415abd1c153e"
  ],
  [
    "0001571949",
    772,
    "223cbf088960c147fd68c39538a739719f0a1cc5961c0f0f0a51dfe39aade7dc"
  ],
  [
    "0001585364",
    774,
    "daeee2e8e6683e1098be6cf3e2c20bd73017134e248089a63f84872149016075"
  ]
];
const fullPins=[
  "10e33ddab18e03efcd08896ef770b0cb9696186462187d338192b117689d7079",
  "c744ec79ae0745ac132635d28576a1cdd0404254026f40447093af0dd8aa2218",
  "6e64c19ac541cc3dfc53e765d7340ed1ee9cbac684a1c856e4728e786782b3e4"
];
export function complete(io,g){
  ok(typeof g==="string" && /^full[123]$/.test(g),"full group");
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
  "8bf3edaeb6f255a37d3584ec169f4f967914384f491633dacaadd39925913773",
  "aecd1a9e5bc46dc4b262067b5c4b6c452a95fbac175b6979ca7640f6201dbafd",
  "dba485707129a487cd4ec876190878f9e621c8266096e8c422056d155f248319",
  "852245e77423d294fb1e9830e13ffa59ccea73c13e8e898c4550b04e2f5475f3",
  "36a34205e622651d1a186c087658139cf604ca6f9df00954b175037d7d9d6556",
  "b979763af6982e14bab5d17c6ef87087eaef649eef5a47a3f92a793c486bbebc",
  "cd292dbac1c95cafce04d45d5d414d1dc9c4486c8b8fa8e6fbbb0ede7dd5a52c",
  "6d9fe7433ea8b316ebf1f91d37c11b8c0d515b7b14211274dc2fdda0d720c623",
  "a973ab6795f8a5b98a727cf402e463bd8b2eb6c1165875bdc81d35f9eb1b6b47",
  "62e48e9685115fe6e6344e815b01ae5558e552998ddd66cd7551e9ef3ba7ea78",
  "47a9a0f5ba338f08c8df70cda9794a21664a50ce8d2f013681f746a4caa854e3",
  "e03e0aad7fa14eaeea08e9232d9fba89691aeaa4b9f9eeb350666e0d495b4aa8",
  "0354947cb87e338bd1bb10fa7c9d617fb6c07478df11f8eecf50de0914a40250",
  "8064e1275507bb1de037662ffca4c657d45d16a949a1071773d53c84cf01f76f",
  "3503533d45bddfadd01aa5cccadd16432155a565e6d45e74aaf81265ca942e9c",
  "91b765523696b01127932be1054aef43e100e6fbf8c698a0fbd673588c40c1e4",
  "62f653dbc38db865f67dbe65528d6e63df9245c944e42bd39a4a49b301596891",
  "d3fc5dbdb3d5972c883b12ca444854c99edbc2202e8ccb3342151e8d24fa0ffa",
  "a8b7831e51cb7e2e87ae2fdc987b76a8b9be672272162b26f5aa002939df99bc",
  "a4458517e141b37786f8931a7b43ca53c9ce48c1d89875911bb03aa64aed8473",
  "0b50828f5d6313b0f8ff992e51b9c91caa42c0941b1f86bb4c6be4f65a9181a0",
  "befcc541c8228e8bf26250b864dc7bb50bab36c2ea58bc456a2729ff5b895f8b",
  "69d3c23799a36a64225b2c72d076a78d710848bc4ebbd6a2e82e897151e0e177",
  "37436a3bffe6c775da12b6c7b8242b47e8e617d815c3a301eab2dc7769d45267",
  "00b0216eacfca825649dd68f0889b6cb798235d7bf225d6eee035aaffbdd5c4e",
  "107ae740c1129530372e4556745e64a26e7a022cf157d45221edcf9841916d19",
  "ef2007af2e7ace94d319968ca2f39cfffe50f4b96e19fecd4ffe41f69b506f14",
  "325b225e5d6b0603e39690766cc04928c5e390c0d30e7a6a3c73ccebc5ef41e2",
  "f76d069770771ffe0bf712dd47ca9e02a1766cd5854f04e498071271f40ad577",
  "bdd39e895812eaf3d2e36f1aa38366bf4852858a05bfff47eadbd5ba795f556c",
  "02fb2edd507cab8fe1a1cc32d8db6368a1e2a0d467b167436a2021396fda5b32",
  "db5e8d54cfb6e85eda03bd58042704d1927abee1bea9d8798a0319ef2e25ec6b",
  "49eddc8d78afc99c63e8a0d11ba460cd379e982047c5f1f7767fd61f053cb8ac",
  "9032a961be8a162f6ec7ccfb15ef80585f181f9cf80eaddee177fbe33b580ccb",
  "7243438c8aa079bb32db90a66a26ed6ccabfe4ea74fc6b7712950e3853fe2ced",
  "30bb6c1a3646b8dff51b0caf350e88f11a65c0989f0595d015be619c80085188",
  "fd9b0ab41e6d3d6a5cd2e61c54883816acd93189cdcbcc4ac701e0627f259dc7",
  "ac8b775e3ecb07fce05e3287a5a9b1979cdb5a7d842f0cbbda30c00496362636",
  "346ecbce08806880efd9a5fbd5118f31dbdb60d5cb3a799ca3b8eeab56d1efed",
  "43946a1cc0ae65606cbec17214f856baa7942f3f319ed431d9bde8d949882d69",
  "162b1d50b89a68f97a1f36e58eaaf9564e837087c98dcc612f45fe7a8998ea9b",
  "fed23d83b505b14dc0c8a117c2e759ec4737813fefeecf247589debec013e29f",
  "01859301b31d53cf1ebbe90ff4a113648861b9e5503ecce62d3af5ac5264e316",
  "1f6df112b2320adfc0dda2422219a1803688724cbd6af31f096c171fe6f5b9d4",
  "6f144c81fe8c1fec0573dcb350477edc067705be056602441fa7eb1c5bc333ac",
  "8a061c7eca61f774ed0fc5960cb157c742ac553325f94dee7711d46d7cf635ac",
  "39a5a36b0fe6087772997a056ec2ec53c28b05e86a13d8b9ac3ee70b337b9d02",
  "2f842837a581caf4844adb351410e29d1daec433d3c83f7bbbdfd97aedb542f0",
  "98d1f06bee975ad86ef2541a95431784cc5699afc3ec8ea69be7a3eceef32940",
  "633e11d502039c9b478d08245b09f6de47f32b13101b024ad59a0b9d76a0fd1c",
  "cf037f6557a17c94383088340d4a05e18c637068447ba08e7d1dac30cfba8146",
  "42142f88e83383f065c3bad72701721f788340afb269e1bcb5a685aa9bab8ebf",
  "39ccb12e742ddbe013d9fee6a0c4d953a527f2e83de1e77c0498d983ae73aa2e",
  "23e737d4e6dff5a585612fc3c4ecaf538b232acd6a3886f0f754f3999fb2093f",
  "cb568fafca075f4a597f9dec3a17b987fde89fd8796c645414dcbeea35e8ee57",
  "af5d0401a354c652ab8916259c088b14d575b6d681de5095182ff3ec57a5568a",
  "bbf7a6c8b510143a9d631f46d4158527dcf848542a6bbf2c52f95a68b25aa888",
  "2a319a6edad0741c363536397152e3f0d0d8f3a9a6d0dd005cdd05a0883d921a",
  "4d60b7153e7e1267b74a3ddcbea379ada765cad9d20d0c1874341b830e57277a",
  "25913f81c2360d1fd99f69595648d6f5784ed2ec0f5d9af066e1131b7af8461c",
  "96bfa095f44fa3a12dcee50d88dcd5480eeec62257cee095d7e2be72e57b63ba",
  "66a3c99b892172e3bcc571ce47cbe20d5b7d859167e416bd0af68b3e36f89f33",
  "7e5a8f35298016c8235ec2bf277e2a03a930d0d8821e8a2549b642634e34d125",
  "5c7b9a43099fd10e7329574b9d653468476477fda18b6fdf79c633a52bc87c40"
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
    ok(changed===digestHolds.includes(cik),"upstream status");
    ok(JSON.stringify({...x,retrieved_at:y.retrieved_at,source_sha256:y.source_sha256})===JSON.stringify(y),"fact drift");
    return {rank,cik,old,current,prior_packed:priorPacked[i],packed,decoded,delta:b.length-a.length,
      retrieved:[x.retrieved_at,y.retrieved_at],upstream:[x.source_sha256,y.source_sha256],
      status:changed?"upstream_digest_review":"retrieval_only",admitted:0};
  });
  return {revision,previous:"4230b703c6dd5e18a73adee7acf3ed3c94a9ca52",version,changes,approved:false,admitted:0};
}


