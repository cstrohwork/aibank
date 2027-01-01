// Node 22+. Run test_us_cash_scope126.mjs with the pinned main checkout.
// Signed growth in bytes for existing gzip paths, descending, then CIK.
import {calculate as prior,visible,bridge,baseline} from "./us_short_history_scope125.mjs";
import {catalog} from "./us_cash_strip_scope121.mjs";
export {visible,bridge,baseline};
const revision="7bb9f7da12fccf7243be217814fca091b093f1d9",version="cs227.us.cash.126.1",vintage="2026-12-23";
const scope={start:786,end:849,denominator:1872,previous:"bd10b4d7f3c49802578bc91b79818fafb7e97119",
  baseline:"b5457adbec3a48f4549bc3f2c39a6ebd20a67135",current:"fc12aa5c610192395cdedbc364d8cda94f6427a1",
  projection:"901e669be19f11fae4cf697639ca95f5a80cb7d5"};

const files=[
  "0001022079-7fef4952899b130da3770c521cfe2c974639e7ddc50d48a5d82d68046d3174d0.json",
  "0001022408-13f58bfd4544f367fad125bc508caf132d7b731ec6c8c3071aa3e980966eb4d8.json",
  "0001023024-ed37310175e05e38b31575aaea4e8b449fe31cceb4a4579d24ae8cb7f5a3de00.json",
  "0001026655-8b5ff85f1dab7ae340d02ec80c703de1696bf613faaa63ea0fe611f8cba16da9.json",
  "0001030192-84eb32b7c48c0f0811a8914c7b2fda01c21df1d8f3924fa12f9c4025304b04b4.json",
  "0001030469-14684db0ecb9787a1ba64c385305f161ed875dab1e4bfcc8a7bf300b6887f59b.json",
  "0001031203-bfbed4a0d2ef20fac7248068593ba1cf5775cc050b3c942a0d808c5ecf01d961.json",
  "0001031296-e1c446a3662991e1c20c72f726e430455b0b93a7ac80dd3638d9dedf37d71738.json",
  "0001031308-e1f399bc5e2103b1e84ee3570a45ea692e4988d37d777ecf435655940e799096.json",
  "0001032033-8b0e828eed733afdd253a842fbef0f84eed8813cb82016f5341ed77302169d19.json",
  "0001034670-aa9446f08ad73144f3fa2b4bba34eb5ca827251de84edab4ef8b00f5803361ab.json",
  "0001034842-bbfa67428f46b8d77094c5d94bf079cadd058196a61e99fb798eacabe518dd63.json",
  "0001035002-8d83850d5f95f6b64d9d537825702510a4c5ded2eeaa4bb63dccc943c0549a21.json",
  "0001035443-451a9e4ea07c760cec66c6fff2c3f6c85c720d876248ba57fe5826e96f95123d.json",
  "0001035983-93a324db799e99969c0cc5dfd5d7d5aa2cdf4d969701fda7d3716cf66feb34c2.json",
  "0001038773-2d131d0ff8a48bc516895df3eded5e1930e150c17d2312b3ddda406a86fe7fa0.json",
  "0001039684-07fdbdf504df04c30551e456440b83571bb1a349d2b84bb379077f59c17151e4.json",
  "0001040971-561e1fbe55aaffee8cef308ce859aacfd35d469689f25578e7ad8ba8c4b0c0df.json",
  "0001042729-8b263b4beb312b01b3c585aa0a65c6c193ba2cc114a3fa8011a4114010006010.json",
  "0001043000-875bcc304e4044996eb2642fb8ef0e78361f4df6f573aa6a4b43e494c8a6480a.json",
  "0001043219-38a4d8ce122dddfdadb8a52d1dd1da0f0ac71bd7d685c35548fba24ba85dc385.json",
  "0001043509-c7d1cf11fd2c54c009c042e6bc7c85ba141e3f2d398f1d361c656adf57552357.json",
  "0001045609-694b0697f740fe1e8c851a67b2e5c5d765d45cd6a68232ff8931f4480194ca23.json",
  "0001045810-a0909502623adea5db2d81db9c7d7b744b59c21f87538ccf4f980d4e209ca740.json",
  "0001046257-02f3061c2133e7a9bf4e99293a25af742b678bde63c13a70724d043ebd6af6ab.json",
  "0001047335-45242e83adf1d8409cba929601be57e4f00d79fc94a8d56d804a0def179240fe.json",
  "0001047862-2b7f36d38c17c5391bcae007f1dba005214a3b885d0bd5a7e5b55e90a735fde8.json",
  "0001048286-a71e96d6fef388a7a38785f0c8badb9a2f4ae5c06bc54ddb72c52627c0f2f530.json",
  "0001050377-00f80b1fcbda9d2cdf39c9b470d892e9ef6ce4f2c2792fbc7dbd889f0cec07e9.json",
  "0001050441-0637949ed3e1a5dd464c0175db195f5d40326787f3bf017f961cf8e23472439d.json",
  "0001050446-653703a27e7e90caa875acc8d1ffb627547efc7f44755d0964e0b71b349a4731.json",
  "0001050797-eeca1009ca47298c4f5316179d9597c0fd5670c0df88974ad6dbb705a78759bf.json",
  "0001050915-05865f215449694410b4fb4d3043d3eb864d36a21e26d40eedd506b894513733.json",
  "0001051470-c13842c8c17b737b52a53051f111c7e56f47b9e44914a3b3818f4d0fc6c38114.json",
  "0001056288-d9ed3bb360b0bdcab9fcba46ab29db762535308d684f9d70250d3f80fa97a76c.json",
  "0001056943-bdcf9cacd7291553f34d649c9ad25f42e9291297067f40ca4b02d04d733b3e50.json",
  "0001058811-67a7fb8a163c398c540ffc2fd84f2a7890405e76e039b279b9be925d2e5fc209.json",
  "0001062579-ca72f724deec36faa061e2c82ae3f701211d5bb65b378e27e42f2b811a6a6315.json",
  "0001084869-35492f4bec965e716de5ffc6e7064b91b63edb3afadb871b8fb6b7878d54ff15.json",
  "0001090009-39634d216ee815cb5e3de5b6b164f5e88f4b8ef3fabd001ca5acb97e21bb4007.json",
  "0001096343-b9913e6b1c8612a30f26148c4b3f2d5b7a880e15edc4cd880691cf77f97a4af0.json",
  "0001098151-b37590bd3462c387d4f676e7d1df8e58df1528d5a6e1e7ea5ddd944a5aad9045.json",
  "0001104506-47dabebf9e55eccd6dbabf03f6ca9e961bddfeb4879a347d3996e13dacc6c4c4.json",
  "0001116463-4d538dec9f625037a87250709ad861a5e2cea8d5d691bdac8d58af5d10597eb7.json",
  "0001121484-a3c0bdde00e3df35dec286b9eaf99d9b1206fd4b6699641e7641529a7d303138.json",
  "0001122904-a71372f4819c730057d96840854455d20b398a8e7e7043137731ae6c02f6a865.json",
  "0001124796-f2e9fe48c1ab554dcc29f8b8247ba742f99a6c58b608b6718497fbf793069ef6.json",
  "0001130144-7d4485da61cf64fa818f9cf82acbc32dba07901bea9612f2c702ed562a2ac7d9.json",
  "0001130713-b00678f05514747041e984c8f69ee89eb415a854eeb3ee75e07d7db182a5315a.json",
  "0001133869-04fb2c1939badd7a053d401f5f14a8a16c9154593ea76dea7d057714af3a1d01.json",
  "0001144879-99c76fcf7a199a415b69a5b88aafef28d5e37d5786d59352b2674c9d1389c55a.json",
  "0001157601-3fb6e6d7dc731c03a6937eb9c2de91cd20f650126392255a4fdea82ba8aed88d.json",
  "0001158114-175ab42cc76adf7bfe40cb0282806e734b3c6673ba554b0411b08798ad7f98ca.json",
  "0001158324-e4fceb00271d55676f44c2d1752872eec0e675d5f4af8e1d1f1b4bded37ded20.json",
  "0001163370-1a5a6a52625d452168bd89876ea3a946fd18af6a83d45051e704180c26e23fc5.json",
  "0001163668-9809f99cdaf5f6bdf742e7d65da7db4f096cb620be812b2d2d68c9847780db20.json",
  "0001178670-10e94008cb9d5759346967c60132416c87994eccac8f7bd2cc565583260f7ca1.json",
  "0001207179-68d3ba7a3e4b015fcae600dc3245dee7b7a96b92cb54a2d755fd2726abead958.json",
  "0001227654-c973fa9874eb9201a1e8e52ced4b2a7d90047a43cdbc0885eafa15014862069f.json",
  "0001228454-f89ccff660b87e242eaacf8a77f647370d0154d406c80209f815ddef552cb27a.json",
  "0001236275-44d69f5d0b6fb22ea2870724561c66e5bfbceebcc28f33173f6c1e6c2245ac8b.json",
  "0001253986-560ced5381d05ad165b131127e90248c01fdecf4eabc72807232af7b8f4dd283.json",
  "0001258602-cead890a4430a592c651d39828c90eaeed95b7c7a343a01f237440208132ba7a.json",
  "0001262976-44746a8d63a6a4099149e6bf3ff1720da4bd22f2089c1a3cbf77145a1378252c.json"
];
const facts=[
  ["0001022079","4f310b3e680614956f2781cae157abe51420aa54","14d7e176c9ced8f636e6b75c38582823a30fb4eed092aa269cee8acce97e2cbe","f942e1b1a6de8c82c484fbca1f676d971e0ebb47ca15072d3f0d202fb1eda3e2"],
  ["0001022408","e15ce4dae54286ebbbdcb4b76da63709a2810b87","f8b4261f432d57aee940b1c67fc3a6b43ded769bed98800b1b621b464423510a","f29d522813db407fd8205ecf5f975af3bcbd170e61c3273d4931f2f0ca9d870c"],
  ["0001023024","fd3d32dfba8a9dd9dacaccd4118880a3fcf8245a","5c002a6209a97887f9bb4558ad7d1959b899f3af15accdc40717c54ae1b3b90e","8589b28b94219d33a2c865e85f73a41748ec7d68f4ba9fde791e76ff277aa7ed"],
  ["0001026655","722d26c477a56459a2d381329878c37f0653b34d","a346f775f036996c7c2be16b0b4c60573b98eac4dcb014a6a964dc5606e970b3","3058ff7a26075bc35b06e573cf016fb242de93b4b7405d59c3c02717614196a7"],
  ["0001030192","f0c4a8dbc4a3585de34140f3cbc2a6975e7ae8c2","d973e0171d6477a548ae507e47684153aa74a601fb792504530e4352486ca1d2","2649602e06953fdaf75e5814853122d44b9b4d85d1f4c2b7cfc49bc61c6c34c7"],
  ["0001030469","6112734c2629ca45cb70cd46bae3667a444ac601","f46587a92d2b41f8338a0c572293e5c6332ec0f738ef915c7e6298793e2410c1","8664da2409f1fe9894eb28b88939f26e27027f945bbb27ebaaecc76062434d43"],
  ["0001031203","f4877dc10dc353d238f990ad4d7b9a63cf266c3c","7a2d5032a8cc2d448f1ab9a3e55995e41b55aa92c9ff4e1868ff59bfa2a17838","d4af6b7d7372785c0df4a369e9effcad584e32f1265327b2ba01bc269b8acd5c"],
  ["0001031296","fa86f7493ca44c3a1bde9dd74da496591da557e9","890aad20dfaf0e68a711e330c1efcd2e8a5f5e1ffb383a7c8e8e3b6e89f84638","9bb6e976880d550a2ad7ed7be9d9292cf7591258916f2160f2ff4c2784a6cc6a"],
  ["0001031308","c9010188d09676a334a9144bf29c86d406202976","2f54c43098f7ec5941fc92e789905045862a6caeacfa536e328a8ff5023954fd","634979760a0403d08de1710273ad368f1f480e3aa293a291cd61c2292dc1e8b9"],
  ["0001032033","b0870caba6c0688fefcda448c5fd60f892bda636","316463c51acf4232250f129eaa7a1c0d1205b2f7365c55ab6246929e6b4ca63c","2ef85444d87d64d988d243c89230de9619ad12b8e35e31717e75ddbff4497c0c"],
  ["0001034670","843edb6f7e4529eb823bb9abd641a319abeead4f","54b9993900c9a3e81bdc4eef6d9a23849c5d9cb3178eb8aea564d7ae634659fe","7c16cda5a9892389ad90dc4ab86dd7a75e303193f274dee6dac449d9038dd220"],
  ["0001034842","e7c621e1d99e4d1b1ffe9a603d194a8e8436cbab","2fa6d29c591410d6806c6fb258049ac646cc21fd23c6d80ee9fa160708c30cf4","faf356f97c868d1f417333c25b1df971bc7aeabb00ce1b9944b3673d392fad15"],
  ["0001035002","3f50d434e72576494fe76c0a95b84ada5c82053f","2304b9f2b1b6ee7d78164880c7e3038d3fd563f5bbfb167403d16e4dd953ae41","7f1fddd4c6b615cd7559dd21992e4a64f5898b06077d5562713575de7606deef"],
  ["0001035443","ca3f2f64e4e31bdaddd6ba08a231ac31f341a334","5a280278de60831c09343071f57dc6aa6d20e2429ca55f16029da0562bb35bef","eca89507452ef6f2811ff5a8df40ddb97223a64e1d4433ce50d72a0c12874923"],
  ["0001035983","d66a945e3685f5e08b3f57288fb4474887c9c373","0a6891d8b97e8ee72bdda4d565ce89b25375a3ed4f4c16eefe7a409b132cb604","de60e295b25b9f3b68d723f23d9f105d33953684e89dcdc9953454be65d37757"],
  ["0001038773","52b0e34ca5f514d1f4e9d778b5360a68d3415c1a","e6584c988739d5cad4c3ba7ef2884358f164663b20e4510f4dbb0a508ff0c9d4","a1684bd18d84f6a2bd037ae17822118027d294f5e52b2180267e8267f08b62b4"],
  ["0001039684","ed498b071cc29352e7847135365c3555f4531e0b","5e5f1550176819b167d5e6192053c145b7bcd8c5634a21bafd5301e57267fe57","bca3ba00081765ed193d73a91a7aa25e5863ca23c00f4662f31ad7af8095ca40"],
  ["0001040971","c91a8af476cb1f610de547836e273938b440e6a5","09ccbac2955410f66ed306d2b9d2d562d69441a16bcef0786459d1182f08a2d3","f42ab568ba3a9a5dbb660c9c838983b63cb34c00a1c72961648f29bafaa9fc47"],
  ["0001042729","d03e3653979e0dc77a1c6031c2c264efaf8fac08","86a749c4e553e8fffcb7354fc51ed1e25b4252473fddd799a7bbfc80a7119b04","fd66a0185bcda6bca90769e29adf999b7bc78ae4c8fe93a57e0b0351792e350a"],
  ["0001043000","53c086976005c05ef4763681bae6ac879c36587a","15ec868c95a90c48721a535a3ba276fee6a3cd74829071fc548477f895617e7f","52520b61a866dc81f6e65f98736ac034006d69d5a8d95f7e60f19e085855b723"],
  ["0001043219","a441ae44462f4d123cfe73a38f26070ac09383dc","55123c27028651850daf0bfc0e3e019e73fe9fe2f2e46ac1693d9afa68e10c1e","1ea7f5a57f4cbee47138814762e12ea197ddf8680b4e6e7219f7de26fd549313"],
  ["0001043509","665a877e2c4a5099cadf3e767e63a836c77f2231","6ca0cf83cec30ff918c350f06ec65137be2071c5fd5795a69a1a647ba8e03818","f9e36702ebf157a005c06cb86c37c835acac16998ac87ba048f03054ed3ca8ad"],
  ["0001045609","539cd1459a4d7d2a9d5a4f5106f1a073bf16b9ef","ed38bbbd623d699225ed1df443be5d5dc56ccfaf7eab80b1d889603f1d9b31df","a95bd4fd1521ad52ae59507991847d63461c912d3d6518fb3fc361451735c8fd"],
  ["0001045810","e954ef167c51c0aaf5047d912932e4ac980d21c2","651673df8e957c6a9aa09a9fb4c19ef12b2fb6dcb20c1c5d4f15b2eb309bfa87","377ad0dfb8bb8ea1332bfe40de2c42e44a38b6c9974fde62ad4cddcdf6bcdeea"],
  ["0001046257","e4c3f389024a62c51a762a58b4bf50fc3131c23a","9b4e5a6ca6271730faa344ede24d57d7b7c7fc239736327ddc6fa727843cdab2","2b501e50b3a43dbfa1e39ac2d10644f4028ea8891c4f9be1cd83503835c4fdb2"],
  ["0001047335","c2b590906980f8ca728bda6c674ecc29702d9b22","efd0a295614cc08c2ea292d14532bf6d684ae9d026b61bddf1e137c41da5142a","3a8c7b62c5ad8db5cc9cfc3c2830543f71fd1cbd294b7a1f8d2e4bc271ef6bbd"],
  ["0001047862","9c750f9f20ff38ff54a2cc2071c1533c2f4ca58a","c8e0a75749071f75f5a435cceb0caef9f0cbc08a84fc1282b82472891e9f19b1","6a22ba0a67416445f14d868eafe3a60841d42e747e3c5806885f9a979caaf273"],
  ["0001048286","96c566c8f487f673efe76db6ad7189460a7b19ab","2dc441236c1091d83f623b216b8cb587bae6dacd1c93680a70f30e600b8bb0a2","efa37ffed4bda0421144e76534637e30245af8c46c930bfee095d281cc4fb3c4"],
  ["0001050377","5afd5c6449a60abe10068ff13a6bba89b2b9724f","df497335495faefb0f3ec98562d7dd34db05c44cc8d585c59ddb348271678a3a","de15a9fe7f1340db79a22b32ba7c03b5f9614f116428b4286a613848e864dfec"],
  ["0001050441","20486b381b6c08fda1d43983abec6a7e52e9e3d1","c70b9a281b19b300be1c12ceaa2a870e926740eb347f3af2ef440554a8ef29cc","d15a549d5bd81b7174627e648259603881f3c43a0b6f9c4ea8ef95c1c4c4b15c"],
  ["0001050446","48b4ea84988d125b8aa85248b5a4ae727a7b4d46","39ddbef7e44b296af86df2571bd9712663dada7f797c7ca23315955235111b87","9ca5411de6135d1f6f87b2a949a2f1e3a14dfadfcaf9241c80e43e57c718db58"],
  ["0001050797","6646a5c2abc12916d41c81ba4bc362142b471961","a0a9e823f45e205065a71776febc2ff68e4c183a37282c9823745743e2702a9c","bcc99875c8d9e807b3a4cc2e2c55bc39e96445607af7e85abf8ed23844e4e359"],
  ["0001050915","5f40ab2a08decc149c35b67e13711de6d24687bb","80b73af308f3f8a5abd712f110806d853e41165ab27f91320586e833d22298c3","6770be88de0d383342a9030802f57fd747f81097b0f31b976627c35ff71f75fb"],
  ["0001051470","4c223f7c034cf36581d5bbb70cf1e2c4566b5efb","bca6187ec50da3b7c53466278612f037aa4189f699f00872bd5fa31ed17decff","e339bc94134489049e850d0f50cd312e9ed8e92d40ba1bf5ac5081be0de5cf84"],
  ["0001056288","3bbd69e2ddb37dded16b7f7e8e722d41fbb80e5a","5c62a989e3d2b306a2f7d640b4df99a0c9ea0586f274a6cfd3fb57557abf165a","e6dc07c5aa07067f57f47739c08c5f327dfe008d5bd946733c5e3eb03a9861a8"],
  ["0001056943","6253b0a718062c43e0d8d1c1046d0a5868296cf6","6def67a2a86127f21025c75dec0850cd1388fcacc9051f061dd2234f68cb6ee7","102e970c9f7c3760dcec6b9cbc284835f8081224084825c75f056d51c568f19d"],
  ["0001058811","f5f45d9f0543231fd368d482b7e55a9c813396e8","b233ede028fc6f906c535a756404c9f97d78f59725d49c13844e538a3f916aa1","af791a25bd33088c2a27f9d3ade6ccf367d7d139bf98933713ae0ec687ed3c10"],
  ["0001062579","06371d3e901f86e4be148cd762288592fe7b637e","d414fb5f952698ab4a07d22112ac7ed475e7d4959a3559a7722e04cad6848f7b","bdd4d7f1747c5ce36c546a6b22e9b9804ad75d818dd63a7095dc6ad024fbf62d"],
  ["0001084869","2583e9233b3506a753c9e697b763967b6eb46283","1088c774dbb1595e0729090c10426e6bc88d75f4e006fd4536479d7606e86dca","be16139b203a669076263db0d088c7679b7af872ca2932331213ece1f086e8c4"],
  ["0001090009","aef192a4aaced753a8dab87075045aa821b836e7","1cd6da5b69cd6d2de0fdebb37508af84f4b779af8c2cd5c829fb2875170bbdcf","714aa25c9720decf20988fc7464e775a3f324fd59a5d5c0c1f31fff7eebedb82"],
  ["0001096343","afd1dd208f936c6650d75048fb670cd5e08777d2","5ffb61ed8a6ed1bf77eee8d13deef35b87f6c586c077a37326f4087af94d388c","e68859d6d815bd909ede7803b9dd8d776a0295174c22ff39012b66ac275418f0"],
  ["0001098151","3147103af184753c35a2959a304e70a53c0fe8c1","00846cd4e4d750de30d4098f342b8da9b78a1d906746d841a417802aa93d8062","04bb7e2007fb62a9d11385efd41483b45389b331778e7c3ef5210c564873dad2"],
  ["0001104506","f96ec96f843e908254f28bb6357e89c88769a13c","36abeb0a55efc6fa8a1804f38cd4c9fa7d32f025d3a3e59f17b07a8ad11b016d","5ab5e967e7a75abb426211c3bd22b2cdea85d89629804ea995b0eaf4ebcd7f4f"],
  ["0001116463","27e3b5a2781670ed868c8fb46c1a54ccd70e1a96","fe4a41c6ba6532ed619768b74b111efc193d5615f73671ae3bbec8967a1d6732","595d46dde6fdbed867de0429241c47b7c5f89014a155a5016a40b6037c3dcf79"],
  ["0001121484","740a7b8b1b5c89fb02f18a86a556aef5435f5630","a51db8c6d5f6d4394ddf668cbbad895d9df0d9126f2f01848b88ac9e91a177f0","0d25cce6a0e48fda23be5a4b0377d6004202dbd34ea290e97963ae7d397b30e7"],
  ["0001122904","c56dd97a7efeb0d81c67cfca42d1a55a87b3f6ca","7bfbb462678a070f94ea3679330a9a80d02fa7fdb87cce3cd8a4ee4618dfb767","335cd423f245526fca8b5b490814983394e9fd9b4a39bb1160e903b537322f4b"],
  ["0001124796","e4640bb62b9035df5019c183e37b816836cfce3d","33cad5ed3dbbb79945ea6658800d81240c8a7fec3254b51fab1f08bff4e3eeab","1765bc07d769e4a0b6105d403635fc4c85f66112f86f9705f29a40f00dbdcafc"],
  ["0001130144","300b9c78a080af5c9c3b1e94ac6f2cffe9b9bf6c","2702dd61bafaef583f3dedfda7e6f53b680a91eef50192f06d35ac31f56130f3","74fba6cadc4bee66d683d5a95557c813f553f61c42fdcdf09a130c26b7262423"],
  ["0001130713","506a23acce1e4f9b75ab18889f954b106fbe939c","e5da27b98a51036a25f4d80f6270b5b4f3a6dccdcedb633aae095f54bbd08c36","abca03bf0424597ef8d7a2c59507087324248ef21b7347bf45d4fddaf4a5681d"],
  ["0001133869","13725f234ee0607c1f800368099d7056fb417be7","1a561a57d23274d65c7c472469cec928a00f93cc3a7e1e901551d1ff5b830fea","389353c2e41005998e42dd4064700ad28921174c49313014af5aee46448c8485"],
  ["0001144879","1aaea83bb17a10f142137a625ffd57eacb175ca5","a429cfe279c854e9387c2ad0762774752783c289db6fccb1ee12239e9082f81a","80f0f50865e161e84270fe52125b0e69a7b974192291293ebeed5a31e157aba1"],
  ["0001157601","142f27d233232a50ea028b1710a393cc634fb015","a733cf9eb5f606f16ba5f44651c6f472217d6dbfd77839f37059673f2b5997d4","cd4ac74987849cb4690369f88a142e077a25ece750cc14ac44c9b883dfa28bd2"],
  ["0001158114","78efd90fa66f6f129d5ab9b5653a29f1839f5f94","6e62b65d262db3482d414903ec3d0854099d1f68b360133a495e6e0d97b17c49","e6ddb6842a411658cf9abd21ef078e77ea550818c5946f0bb847214b0d58a1fc"],
  ["0001158324","6b805d9d14e2a9c59ae60107b94d22473f8cfbe1","12c5f2eb48d7ba5dca2e5b640a5c3990bdbf3024c2c80f5941258feced20fe8a","9e0fec04393eac7b2407ccc17bb4de4a9c4f9c3a8544343bff15549aeb9f417e"],
  ["0001163370","54c621a7459101d0200384d867da43a57decdb86","3d3a8b35babcd0f7404c574877accf33e24fd07b3e3c48af244ec6b7598f1c05","330dafa25e710d2493c16df7e5f043fa6522d033fe4fccaa8cc0ba17a926a326"],
  ["0001163668","86555057d2a31432ead10a38621c4f7656ec211a","992fc79a9130d955a655e6fe3bbfd77ad4d3ad0dba50c7a8afde2e99a800347a","fdc2d55d75acb329d98a5bfd1e9f52c363a926eed8a5cea6e70c5cf9c6985fe7"],
  ["0001178670","3dd4e490435fca333b3d6beedcf8c0fd57b7d46b","0b6a1dd7f2af3159cd73401f4a8b56ceb01158d022d058721e8a3ed7bb5d623b","9961d674fccdc695f9391f5a2f3166b3bf46c8f27b54eac18784739b1d26564a"],
  ["0001207179","111b97413c6e5ab34531b61214a79c02c37f8da1","dc658d36e17f74e8ba42e8d79231c04507d8c6bbc2663ce6f4709e28fc09531b","84a50dcdde2b930e265021bfe6fa6e918642585ee57a145d6307ee9c3ace6e68"],
  ["0001227654","c747fbfec26dfa9b38e38eec090541f30897f58f","853b732a98b426eccc8ec27234ed8d74014128e47b3fa0f54e0b2252616a34c2","54460e8c8b371620c13cce7a6a7c397aa88ac30326fa22b258a9ddf0b308b815"],
  ["0001228454","72467e978d9507a37622309a7d81b1f900418e34","5da2ec94b672f983a8e4c96cd7a70cf6944b10b62d130c4a403aecc4a17d6088","849d9b84972e4f0c4c8d1c79bff82d508501528c2e41ffa59ea1e7a4c90e04ed"],
  ["0001236275","aa2906ca7b22dce79ca3babd850961af2254d196","8e23a1f169cec190fec2690088c01c674d352fe4ab8a0676db34ca8abd26784e","76537f7dcf420cbd53079588584e5a48906481cc0514c1fd5afe05133d09b2bd"],
  ["0001253986","1b85c5bf4929e8a4c9eb848e6ffef40cf43a9df6","a7da2b599e9248015c5defee0b763f9aee829f76f05f8f3bb663d6f6f2b63e67","49a0f90e2a31f57db990ead833a8145ed66eb35274c89337b61daf00c04a98b9"],
  ["0001258602","3f44b2f4b2034452b5df73f6d83a5f7b11bfd674","2976decaba4e4a4bb87d19489297bad5a21f8fa88ba8f9c658936b5edf392b06","4dd920690be7c346d1f44c76a55c648aab36931ee23d299fa40df2143c78077a"],
  ["0001262976","cf7aa84acc34c416e0df1b684669c59fe6fc4ee1","1cd7b6cc0094913f978d2f3d802eda0e7a995fd239cdbce6bbfa2555875cacdd","04e5df5db41186627540ce9f188649c27b94e05b5b951e096acfc761cefba659"]
];
const ok=(x,why)=>{if(!x) throw Error(why);};
function date(s) {
  if(typeof s!=="string" || !/^\d{4}-\d\d-\d\d$/.test(s)) return false;
  const t=Date.parse(s);
  return Number.isFinite(t) && new Date(t).toISOString().slice(0,10)===s;
}


// The latest filed day of the exact operands is a lower bound for reproducing
// this version, not an intraday observation or a claim about earlier vintages.
export function availability(row,evidence){
  if(row.reason)return null;
  ok(row.input_ids.length && date(row.period_end) && date(row.as_of),"no vintage");
  const sources=new Map();
  for(const id of row.input_ids){
    const x=evidence[id];
    ok(x && date(x.filed) && date(x.end_date) && x.end_date<=x.filed &&
      x.end_date<=row.period_end && x.filed<=row.as_of && x.cache_ordinal &&
      /^\d{10}-\d\d-\d{6}$/.test(x.accession),"source chronology");
    const known=sources.get(x.accession);
    ok(!known || known.filed===x.filed && known.form===x.form,"accession metadata conflict");
    sources.set(x.accession,{accession:x.accession,filed:x.filed,form:x.form});
  }
  const filings=[...sources.values()].sort((a,b)=>a.accession<b.accession?-1:a.accession>b.accession?1:0);
  const last=filings.map(x=>x.filed).sort().at(-1);
  ok(last>=row.period_end,"not yet filed");
  return {last_input_filed_on:last,filings};
}
export function calculate(d,cache){
  const b=prior(d,cache);
  const dependencies=b.metrics.map((row,i)=>{
    row.key[6]=row.formula_version=version;
    return {metric_index:i,availability:availability(row,b.evidence)};
  });
  return {...b,dependencies};
}
export function prepare(io) {
  const issuers=[],quarantined=[],census=[];
  ok(files.length===64 && facts.length===64 && new Set(facts.map(x=>x[0])).size===64,"denominator");
  for(const [i,file] of files.entries()){
    const raw=io.read("CapitalSignal/data/fundamentals/read_projection/"+file);
    ok(io.sha(raw)===file.slice(11,-5),"projection digest");
    const d=JSON.parse(io.text(raw));
    ok(d.issuer.cik===file.slice(0,10) && d.as_of===vintage && d.generation.normalization_version==="3.0"
      && d.generation.source_revision==="a2b617cdfd686b9ca6730324fb89acb01d715962","generation");
    const [cik,,packed,decoded]=facts[i];
    const gzip=io.read("CapitalSignal/data/fundamentals/companyfacts/"+cik+".json.gz");
    ok(io.sha(gzip)===packed,"cache digest");
    const json=io.unpack(gzip);
    ok(io.sha(json)===decoded,"cache bytes");
    const cache=JSON.parse(json);
    ok(cache.cik===cik && cik===d.issuer.cik && cache.source_url===d.issuer.companyfacts_url,"source");
    const errors=[];
    const periods=[d.views.annual.statement_history.periods,d.views.quarterly.statement_history.periods];
    const fact_count=Object.values(cache.fields).reduce((n,list)=>n+list.length,0);
    census.push({rank:i+scope.start,cik,fact_count,period_counts:periods.map(x=>x.length)});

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
  return {revision,version,vintage,scope,census,files,facts,catalog:{...catalog,
    availability:"Latest official filing day of exact selected inputs. No inference of time of day, historical availability of this cache, or consensus.",
    history:"Evaluate only real available periods. CAGR needs n + 1 annual anchors, TTM needs four quarters and TTM YoY eight. Missing windows stay null.",
    source:"Index 9 overrides issuer URL. No non-Companyfacts exact mappings. Frame only from cache.",
    bridge:"Prior FY plus current YTD less corresponding prior YTD or full FY. Require strip equality, period alignment and matched cash/capex accessions.",
    vintage:"10-K/Q or amendment filed no later than the pinned cutoff, valid duration, us-gaap USD and accession. Hold other forms, conflicting revenue definitions or later available inconsistent comparatives."},
    issuers,quarantined,admitted:0,approved:false,exportable:false};
}
